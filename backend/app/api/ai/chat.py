from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.ai.common import (
    _ai_service_stream_response,
    _ndjson_stream_response,
    _pkg_attr,
    _relay_ndjson_events,
)
from app.core.database import get_db
from app.core.response import success
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.ai_chat import (
    AiChatDecisionRequest,
    AiChatDecisionResponse,
    AiChatRegenerateRequest,
    AiChatSendRequest,
    AiChatSessionCreateRequest,
    AiChatSessionPinRequest,
    AiChatSessionRenameRequest,
)
from app.services.ai_chat_service import (
    chat_session_data,
    clear_chat_messages,
    create_chat_session,
    delete_chat_session,
    get_chat_session,
    list_chat_messages,
    list_chat_sessions,
    rename_chat_session,
    resolve_chat_change,
    search_chat_sessions,
    set_chat_session_pinned,
    stream_ai_service_regenerate,
)
from app.services.resume_service import get_resume

router = APIRouter()


@router.get("/resume-chat/{resume_id}/sessions")
def resume_chat_sessions(
    resume_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """该简历下的会话列表（置顶优先，其余按最近活动），侧栏据此渲染多会话。"""
    _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    return success(list_chat_sessions(db, current_user.id, resume_id))


@router.get("/resume-chat/sessions/search")
def resume_chat_search_sessions(
    q: str = "",
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """跨简历搜会话（标题或消息内容），侧栏搜索面板据此跳转。"""
    return success(search_chat_sessions(db, current_user.id, q, limit=limit))


@router.post("/resume-chat/{resume_id}/sessions")
def resume_chat_create_session(
    resume_id: int,
    payload: AiChatSessionCreateRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    session = create_chat_session(db, current_user.id, resume_id, payload.title if payload else None)
    return success(chat_session_data(session))


@router.patch("/resume-chat/{resume_id}/sessions/{session_id}")
def resume_chat_rename_session(
    resume_id: int,
    session_id: int,
    payload: AiChatSessionRenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    session = rename_chat_session(db, current_user.id, resume_id, session_id, payload.title)
    return success(chat_session_data(session))


@router.post("/resume-chat/{resume_id}/sessions/{session_id}/pin")
def resume_chat_pin_session(
    resume_id: int,
    session_id: int,
    payload: AiChatSessionPinRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    session = set_chat_session_pinned(db, current_user.id, resume_id, session_id, payload.is_pinned)
    return success(chat_session_data(session))


@router.delete("/resume-chat/{resume_id}/sessions/{session_id}")
def resume_chat_delete_session(
    resume_id: int,
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    delete_chat_session(db, current_user.id, resume_id, session_id)
    return success(True)


@router.get("/resume-chat/{resume_id}/messages")
def resume_chat_messages(
    resume_id: int,
    session_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    if session_id is not None:
        # 归属校验先做：越权/不存在的会话直接 404，不落一个空会话给前端。
        get_chat_session(db, current_user.id, resume.id, session_id)
    list_messages_fn = _pkg_attr("list_chat_messages", list_chat_messages)
    return success(
        [item.model_dump() for item in list_messages_fn(db, current_user.id, resume_id, session_id=session_id)]
    )


@router.post("/resume-chat/{resume_id}/messages/stream")
def resume_chat_send_stream(
    resume_id: int,
    payload: AiChatSendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    content = (payload.content or "").strip()
    if not content:
        async def empty_message():
            yield json.dumps({"type": "error", "message": "请输入要咨询的问题"}, ensure_ascii=False) + "\n"

        return _ndjson_stream_response(empty_message())
    attachments = [item.model_dump() for item in payload.attachments]
    return _ai_service_stream_response(
        current_user.id,
        resume.id,
        content,
        attachments,
        payload.model_config_id,
        payload.session_id,
        payload.user_model_id,
    )


@router.post("/resume-chat/{resume_id}/messages/{message_id}/regenerate/stream")
def resume_chat_regenerate_stream(
    resume_id: int,
    message_id: int,
    payload: AiChatRegenerateRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    events = stream_ai_service_regenerate(
        current_user.id,
        resume.id,
        message_id,
        override_content=payload.content if payload and payload.content is not None else None,
        override_attachments=[item.model_dump() for item in payload.attachments]
        if payload and payload.attachments is not None
        else None,
        model_config_id=payload.model_config_id if payload else None,
        session_id=payload.session_id if payload else None,
        user_model_id=payload.user_model_id if payload else None,
    )
    return _relay_ndjson_events(
        events,
        context=f"regenerate:user={current_user.id}:resume={resume.id}:message={message_id}",
        fallback_message="AI 对话处理失败，请稍后重试",
    )


@router.post("/resume-chat/{resume_id}/messages/{message_id}/decision")
def resume_chat_decision(
    resume_id: int,
    message_id: int,
    payload: AiChatDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    assistant_message, resume_data = resolve_chat_change(
        db,
        current_user,
        resume,
        message_id,
        payload.action,
        payload.merged_resume_data,
        expect_revision=payload.expect_revision,
    )
    return success(
        AiChatDecisionResponse(
            assistant_message=assistant_message,
            resume_data=resume_data,
            # apply 没写简历时（纯 reject / 只入库信息）resume 对象可能已过期，
            # 取它的 revision 会拿旧值；只有真的写了才回。
            revision=int(resume.revision or 0) if resume_data is not None else None,
        ).model_dump()
    )


@router.delete("/resume-chat/{resume_id}/messages")
def resume_chat_clear(
    resume_id: int,
    session_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _pkg_attr("get_resume", get_resume)(db, current_user.id, resume_id)
    clear_chat_messages(db, current_user.id, resume_id, session_id)
    return success(True)
