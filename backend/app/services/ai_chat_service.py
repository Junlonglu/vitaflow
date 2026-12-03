from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from copy import deepcopy
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core import contracts
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException
from app.core.resume_schema import schema_compact
from app.models.ai_chat import AiChatMessage, AiChatSession
from app.models.ai_task import AiTask
from app.models.resume import Resume
from app.models.user import User
from app.schemas.ai_chat import AiChatMessageOut
from app.services.ai.token_usage import build_token_usage
from app.services.ai_chat.changes import (
    SECTION_ITEM_ALLOWED_FIELDS,
    _actual_change_suggestions,
    _claim_pending_message,
    _merge_confirmed_resume_data,
    _merge_list_section,
    _normalize_keeping_section_titles,
    _numeric_claim_variants,
    _numeric_claims,
    _persist_resume_change,
    _release_claim,
    _section_item_field_issue,
    _section_item_id,
    _section_update_has_content,
    _unverified_numeric_claims,
    _unwrap_resume_data,
    merge_section_update,
    resolve_chat_change,
    tool_issue_category,
    validate_propose_change,
)
from app.services.ai_chat.common import (
    ACTION_APPLIED,
    ACTION_APPLYING,
    ACTION_NONE,
    ACTION_PENDING,
    ACTION_REJECTED,
    ACTION_STALE,
    ACTION_SUPERSEDED,
    ACTION_TERMINAL,
    SECTION_LABELS,
    _attachment_data,
    _attachment_field,
    _clip_text,
    _is_image_attachment,
    _message_out,
    _signed_attachments,
)
from app.services.ai_chat.sessions import (
    DEFAULT_CHAT_SESSION_TITLE,
    _AUTO_SESSION_TITLE_LENGTH,
    _CHAT_SEARCH_KEYWORD_LENGTH,
    _CHAT_SEARCH_LIMIT,
    _PLACEHOLDER_SESSION_TITLES,
    _SESSION_PREVIEW_LENGTH,
    _auto_session_title,
    _maybe_apply_auto_title,
    _search_like_pattern,
    _session_payloads,
    _session_title,
    chat_session_data,
    clear_chat_messages,
    create_chat_session,
    delete_chat_session,
    get_chat_session,
    get_or_create_chat_session,
    list_chat_messages,
    list_chat_sessions,
    rename_chat_session,
    search_chat_sessions,
    set_chat_session_pinned,
)
from app.services.ai_config_service import (
    capability_supports_images,
    get_catalog_capabilities,
    resolve_chat_ai_config,
)
from app.services.ai_service_client import ai_service_chat_events, ai_service_task_result
from app.services.ai_task_service import create_ai_task, finish_ai_task
from app.services.flow_points_service import precheck_flow_points
from app.services.info_fragment_service import MAX_FRAGMENTS_PER_USER, resolve_default_basic
from app.services.resume_normalization import localize_ai_text, strip_thinking_text
from app.services.resume_placeholder import basics_look_like_template, is_placeholder_value, placeholder_fields
from app.services.storage.storage_service import (
    owned_object_names,
    owned_upload_total_bytes,
)
from app.services.user_ai_service import audit_chat_use, build_skills_payload, resolve_model_override

logger = logging.getLogger(__name__)

# 单次摘要压缩最多并入的消息条数：更早的留给下一轮增量压缩，避免 token 爆炸。
_COMPACT_MAX_MESSAGES = 200


def _sanitize_attachments(db: Session, user_id: int, attachments: list[Any] | None) -> list[dict[str, Any]]:
    """只保留确属当前用户上传的附件对象。

    ``object_name`` 完全由前端提供，直接拿去读存储等于把对象桶当成公开读接口：
    换个 object_name 就能把别人的对话图片喂给模型。这里按 uploaded_files 的
    ``(user_id, object_name)`` 归属过滤，越权项静默丢弃（不报错，避免探测）。
    没有 object_name 的附件不读存储，保持原样即可。
    """
    items = [_attachment_data(item) for item in attachments or []]
    names = [item["object_name"] for item in items if isinstance(item.get("object_name"), str) and item["object_name"]]
    owned = owned_object_names(db, user_id, names) if names else set()
    kept: list[dict[str, Any]] = []
    for item in items:
        object_name = item.get("object_name")
        if isinstance(object_name, str) and object_name and object_name not in owned:
            logger.warning("丢弃不属于当前用户的对话附件：user=%s object=%s", user_id, object_name)
            continue
        kept.append(item)
    return kept


def _attachment_budget_issue(db: Session, user_id: int, attachments: list[dict[str, Any]]) -> str | None:
    """一次消息的附图总量是否超预算。

    单张 5MB × 9 张 = 45MB，base64 后约 60MB——远超 Node 的 body 上限。若不在
    落库前拦下，Node 会先 413，而用户消息已经写进库里，于是留下一轮「有提问、
    无回复」的死回合（RF-044）。预算值与 Node body 上限同源，见 core.contracts。
    """
    names = [
        item["object_name"]
        for item in attachments
        if isinstance(item.get("object_name"), str) and item["object_name"]
    ]
    if not names:
        return None
    total = owned_upload_total_bytes(db, user_id, names)
    if total <= contracts.CHAT_ATTACHMENT_TOTAL_MAX_BYTES:
        return None
    return (
        f"一次消息的图片合计不能超过 {contracts.CHAT_ATTACHMENT_TOTAL_MAX_MB}MB"
        f"（当前约 {total // (1024 * 1024)}MB），请分批发送"
    )


def _save_assistant_message(
    db: Session,
    session: AiChatSession,
    user: User,
    resume: Resume,
    reply: str,
    suggestions: list[str],
    optimized_resume_data: dict[str, Any] | None,
    tool_trace: list[dict[str, Any]] | None = None,
    pending_questions: list[dict[str, Any]] | None = None,
    timing: dict[str, Any] | None = None,
    pending_info_fragments: list[dict[str, Any]] | None = None,
) -> AiChatMessageOut:
    reply = strip_thinking_text(localize_ai_text(reply or "")).strip()
    has_proposal = bool(optimized_resume_data or pending_info_fragments)
    if has_proposal:
        # 同一会话只允许存在一条待确认提案：新的方案一落地，旧的就失效。
        # 否则用户停留在旧提案上点「应用」，会把之后的新结果整份覆盖回去（RF-006）。
        db.execute(
            update(AiChatMessage)
            .where(
                AiChatMessage.session_id == session.id,
                AiChatMessage.action_status == ACTION_PENDING,
            )
            .values(action_status=ACTION_SUPERSEDED, update_time=datetime.now())
            .execution_options(synchronize_session=False)
        )
    assistant_message = AiChatMessage(
        session_id=session.id,
        user_id=user.id,
        resume_id=resume.id,
        role="assistant",
        content=reply,
        suggestions=suggestions,
        optimized_resume_data=optimized_resume_data,
        pending_info_fragments=pending_info_fragments or None,
        tool_trace=tool_trace or None,
        timing=timing or None,
        pending_questions=pending_questions or None,
        action_status=ACTION_PENDING if has_proposal else ACTION_NONE,
    )
    session.update_time = datetime.now()
    db.add(assistant_message)
    db.add(session)
    db.commit()
    db.refresh(assistant_message)
    return _message_out(assistant_message)


def build_ai_service_context(
    db: Session,
    user: User,
    resume: Resume,
    *,
    limit: int | None = None,
    summary: str | None = None,
    summary_message_id: int | None = None,
    session_id: int | None = None,
) -> dict[str, Any]:
    """Build the context block injected into the AI service prompt.

    Mirrors the shape FastAPI reads from MySQL: resume snapshot, the recent chat
    history (capped at ``settings.ai_service_context_messages``) and the
    outstanding pending-change summary. ``summary`` is the rolling compaction of
    everything up to ``summary_message_id`` — injected so long conversations keep
    their early context. ``session_id`` scopes both the history and the pending
    change to one conversation: a proposal staged in another chat must never leak
    into this turn's context. The AI service renders this into the system prompt and
    never touches MySQL itself, keeping the Node session stateless while MySQL
    remains the single source of truth.
    """
    context_limit = limit or max(1, min(int(settings.ai_service_context_messages or 12), 40))
    history = list_chat_messages(
        db,
        user.id,
        resume.id,
        limit=context_limit + 8,
        after_id=summary_message_id,
        session_id=session_id,
    )
    pending_filters = [
        AiChatMessage.user_id == user.id,
        AiChatMessage.resume_id == resume.id,
        AiChatMessage.role == "assistant",
        AiChatMessage.action_status == "pending",
        AiChatMessage.optimized_resume_data.is_not(None),
    ]
    if session_id is not None:
        pending_filters.append(AiChatMessage.session_id == session_id)
    pending_change = db.scalar(
        select(AiChatMessage)
        .where(*pending_filters)
        .order_by(AiChatMessage.id.desc())
    )
    resume_data = resume.resume_data or {}
    basics = resume_data.get("basics") if isinstance(resume_data, dict) else None
    known_basics = _known_basics_payload(db, user.id)
    return {
        "resume": {
            "id": resume.id,
            "title": resume.title,
            # 简历全文随上下文下发：Agent 要改内容时不必再单独读一次，
            # 字段名也能照着现有 JSON 写，省掉一轮工具往返。
            "data": resume_data,
        },
        "context_summary": summary or "",
        "history": [{"role": item.role, "content": item.content} for item in history[-context_limit:]],
        # 字段清单（一行一个模块）由 core/resume_schema.py 单一维护，比整份契约省一个数量级。
        "resume_fields": schema_compact(),
        # 默认个人信息随上下文注入：模板新建的简历 basics 是示例值，Agent 不能靠
        # 「想起来去检索」才发现库里已有真实信息（实测 6 次检索没一次查 basic）。
        "known_basics": known_basics,
        "basics_placeholder_fields": placeholder_fields(basics if isinstance(basics, dict) else None),
        "basics_looks_like_template": basics_look_like_template(basics if isinstance(basics, dict) else None),
        "pending_change": {
            "exists": pending_change is not None,
            "message_id": pending_change.id if pending_change else None,
            "summary": pending_change.suggestions if pending_change else [],
        },
    }


def known_basics_for_user(db: Session, user_id: int) -> dict[str, Any]:
    """默认个人信息的证据形态（身份字段）。校验守卫与提示词注入共用一份。"""
    return _known_basics_payload(db, user_id) or {}


def library_evidence_for_user(db: Session, user_id: int) -> list[dict[str, Any]]:
    """当前用户已启用的信息库条目载荷，作为数值防幻觉守卫的合法证据源。"""
    if db is None or not hasattr(db, "scalars"):
        return []
    try:
        from app.models.info_fragment import InfoFragment

        payloads = list(
            db.scalars(
                select(InfoFragment.payload)
                .where(InfoFragment.user_id == user_id, InfoFragment.enabled.is_(True))
                .order_by(InfoFragment.update_time.desc())
                .limit(MAX_FRAGMENTS_PER_USER)
            )
        )
        return [payload for payload in payloads if isinstance(payload, dict)]
    except Exception:
        logger.warning("读取用户 %s 信息库证据失败，数值守卫将跳过信息库证据", user_id, exc_info=True)
        return []


def _known_basics_payload(db: Session, user_id: int) -> dict[str, Any] | None:
    """默认个人信息的可下发形态：只给「身份」字段。

    title / status / expected_salary 是求职意向，随岗位变，从信息库带进简历只会
    让旧方向渗到新简历里；身份字段（姓名、联系方式、城市、学历）才是每份简历
    都一样的部分。头像存的是对象名，不是可写进简历的事实，一并去掉。
    """
    row = resolve_default_basic(db, user_id)
    if row is None:
        return None
    identity_keys = ("name", "phone", "email", "location", "highest_degree", "website", "github")
    payload: dict[str, Any] = {}
    for key in identity_keys:
        value = (row.payload or {}).get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        if is_placeholder_value(key, value):
            # 信息库也可能是从模板简历提来的示例值，别把它当事实下发。
            continue
        payload[key] = value.strip()
    if not payload:
        return None
    return {"fragment_id": row.id, "title": row.title, "payload": payload}


def _context_message_limit(model_config) -> int:
    """对话历史注入条数：跟随所选模型策略，未选时回退全局默认（夹在 1..40）。"""
    configured = model_config.context_messages if model_config else None
    return max(1, min(int(configured or settings.ai_service_context_messages or 12), 40))


async def _compact_chat_context(session_id: int, context_limit: int, model_ref: str | None) -> None:
    """后台滚动摘要压缩：把窗口外的旧消息增量并进会话摘要。

    在回合结束后的后台任务里运行（asyncio.create_task，fire-and-forget），自开
    DB 会话；任何失败只落 failed 任务行供观察，绝不影响用户的对话回合。摘要是
    平台成本：chat_summary 任务行只记 token，不向用户结算积分。
    """
    db = SessionLocal()
    try:
        session = db.get(AiChatSession, session_id)
        if not session:
            return
        after = session.summary_message_id or 0
        # desc 取「窗口 + 待压缩上限」条；最新 context_limit 条保留原文，其余是候选。
        rows = list(
            db.scalars(
                select(AiChatMessage)
                .where(AiChatMessage.session_id == session.id, AiChatMessage.id > after)
                .order_by(AiChatMessage.id.desc())
                .limit(context_limit + _COMPACT_MAX_MESSAGES)
            )
        )
        if len(rows) <= context_limit:
            return
        # 升序取最旧的至多 _COMPACT_MAX_MESSAGES 条；更早的下一轮继续，不会丢消息。
        to_compact = list(reversed(rows[context_limit:]))[:_COMPACT_MAX_MESSAGES]
        new_upto = to_compact[-1].id
        payload_messages = [{"role": item.role, "content": item.content or ""} for item in to_compact]

        task = create_ai_task(
            db,
            session.user_id,
            "chat_summary",
            resume_id=session.resume_id,
            model_name=model_ref or None,
            input_data={"model": model_ref or "", "messages": len(payload_messages)},
        )
        task_id = task.id
        previous_summary = session.context_summary or ""
        # 释放 DB 连接：避免摘要压缩等待 LLM 期间占用连接池。
        db.rollback()
        try:
            data, usage = await ai_service_task_result(
                "chat_summary",
                {"previous_summary": previous_summary, "messages": payload_messages},
                model_ref=model_ref,
            )
        except Exception as exc:
            logger.warning("chat summary compaction failed: %s", exc)
            refreshed_task = (db.get(AiTask, task_id) if task_id is not None else None) or task
            finish_ai_task(db, refreshed_task, "failed", error_message=str(exc)[:4000])
            return

        session = db.get(AiChatSession, session_id) or session
        task = (db.get(AiTask, task_id) if task_id is not None else None) or task
        if not session or not task:
            return

        token_usage = build_token_usage(
            sum(int(entry.get("input_tokens") or 0) for entry in usage),
            sum(int(entry.get("output_tokens") or 0) for entry in usage),
            estimated=False,
        )
        summary_text = str((data or {}).get("summary") or "").strip()
        # 即使摘要为空也推进 watermark：避免同一段消息被反复压缩成空摘要。
        session.context_summary = summary_text or None
        session.summary_message_id = new_upto
        db.add(session)
        db.commit()
        finish_ai_task(
            db,
            task,
            "success",
            output_data={"source": "chat_summary", "covered_message_id": new_upto, "messages": len(payload_messages)},
            token_usage=token_usage,
            settle=False,
        )
    except Exception:
        db.rollback()
        logger.exception("chat summary compaction crashed")
    finally:
        db.close()


def _schedule_chat_summary(db: Session, session: AiChatSession, context_limit: int, model_ref: str | None) -> None:
    """窗口外积压超过阈值时，安排一次后台摘要压缩（fire-and-forget）。"""
    after = session.summary_message_id or 0
    pending_count = db.scalar(
        select(func.count())
        .select_from(AiChatMessage)
        .where(AiChatMessage.session_id == session.id, AiChatMessage.id > after)
    ) or 0
    if pending_count > context_limit + 8:
        _spawn_background(_compact_chat_context(session.id, context_limit, model_ref))


# asyncio 只对任务持有弱引用：不自己存一份，任务可能在跑完前被 GC 回收，
# 摘要就会偶发不执行。这里同时兜住异常，避免出现 "Task exception was never
# retrieved" 的静默失败。
_BACKGROUND_TASKS: set[asyncio.Task] = set()


def _spawn_background(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_release_background_task)
    return task


def _release_background_task(task: asyncio.Task) -> None:
    _BACKGROUND_TASKS.discard(task)
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        logger.warning("后台摘要任务失败", exc_info=error)


def _resolve_turn_model_config(db: Session, user: User, model_config_id: int | None):
    if model_config_id is not None:
        # 显式指定模型 ID 时绝不吞异常：否则非法/不可选 ID 会回落 None 跳过计费与多模态守卫。
        return resolve_chat_ai_config(db, user, model_config_id)
    try:
        return resolve_chat_ai_config(db, user, None)
    except AppException:
        return None


def _resolve_user_ai(
    db: Session, user_id: int, credential_id: int | None = None
) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """BYOK 与自定义技能是可选增强：读不到就静默回退平台默认。

    迁移未执行、配置表异常、密钥轮换后解不开等都不该让整轮对话失败；
    这里统一兜底并留一条 warning 供运维排查。``credential_id`` 由前端的
    模型选择器下发，用于在不改默认项的前提下临时切换自带模型。
    """
    try:
        override = resolve_model_override(db, user_id, credential_id)
        skills = build_skills_payload(db, user_id)
        if override:
            # 审计走独立 session，不碰本轮流式请求的事务；失败只告警。
            audit_chat_use(user_id, override)
        return override, skills
    except Exception:
        logger.warning("读取用户自定义模型/技能失败，本轮回退平台默认", exc_info=True)
        return None, []


def _turn_image_attachments(attachments: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    # 与代理层 _attachment_image_blocks 保持同一筛选条件，避免非图片附件误触多模态拦截。
    return [
        item
        for item in (attachments or [])
        if isinstance(item, dict)
        and item.get("url")
        and (item.get("content_type") or "").startswith("image/")
    ]


def _reject_turn_images(model_config, supports_images: bool, image_attachments: list[dict[str, Any]]) -> str | None:
    # 纯文本模型会静默丢弃图片块，前置拒绝以免用户误以为模型已识图。
    if image_attachments and model_config and not supports_images:
        return "当前模型未开启多模态能力，暂不支持在对话中上传图片"
    return None


def _precheck_turn_points(db: Session, user: User, model_config, *, byok_active: bool = False) -> None:
    # 提前校验按次起步积分，精确 token 扣费在回合结束后的 /service/usage 回调结算；BYOK 不扣平台积分。
    if byok_active:
        return
    precheck_flow_points(
        db,
        user,
        "ai_chat",
        input_tokens=0,
        pricing_override=model_config.chat_billing_override() if model_config else None,
    )


async def _stream_ai_service_reply(
    db: Session,
    user: User,
    resume: Resume,
    session: AiChatSession,
    user_message: AiChatMessage,
    model_config,
    model_override: dict[str, Any] | None = None,
    skills: list[dict[str, str]] | None = None,
    trigger: str = "free_text",
) -> AsyncIterator[dict[str, Any]]:
    """代理单轮对话流并在 result 事件时落库助手消息（发送与重新生成共用）。"""
    context_limit = _context_message_limit(model_config)
    context = build_ai_service_context(
        db,
        user,
        resume,
        limit=context_limit,
        summary=session.context_summary,
        summary_message_id=session.summary_message_id,
        session_id=session.id,
    )
    text_parts: list[str] = []
    # 转发前按归属再收一次，防止历史消息残留未校验的 object_name。
    attachment_names = [
        item["object_name"]
        for item in (_attachment_data(raw) for raw in (user_message.attachments or []))
        if isinstance(item.get("object_name"), str) and item["object_name"]
    ]
    allowed_attachment_names = owned_object_names(db, user.id, attachment_names)
    model_ref_str = model_config.model_ref if model_config else None
    turn_id = getattr(user_message, "id", None)
    session_id_val = getattr(session, "id", None)
    user_content = user_message.content or ""
    user_attachments = list(user_message.attachments or [])
    # 进入长流前释放数据库连接，防止并发流耗尽连接池导致 ai-service 回调时自死锁。
    if db is not None:
        db.rollback()
    events = ai_service_chat_events(
        user_content,
        context=context,
        user_id=user.id,
        resume_id=resume.id,
        attachments=user_attachments,
        allowed_attachment_names=allowed_attachment_names,
        model_ref=model_ref_str,
        model_override=model_override,
        skills=skills,
        turn_id=turn_id,
        session_id=session_id_val,
        trigger=trigger,
    )
    try:
        async for event in events:
            event_type = event.get("type")
            if event_type == "delta":
                text_parts.append(event.get("text", ""))
                yield event
            elif event_type == "result":
                reply = "".join(text_parts)
                data = event.get("data") or {}
                pending = data.get("pending_change")
                trace = data.get("tool_trace")
                tool_trace = [item for item in trace if isinstance(item, dict)] if isinstance(trace, list) else None
                questions = data.get("pending_questions")
                pending_questions = [item for item in questions if isinstance(item, dict)] if isinstance(questions, list) else None
                raw_timing = data.get("timing")
                timing = (
                    {key: value for key, value in raw_timing.items() if isinstance(value, (int, float)) or value is None}
                    if isinstance(raw_timing, dict)
                    else None
                )
                pending_fragments = data.get("pending_info_fragments")
                pending_info_fragments = (
                    [item for item in pending_fragments if isinstance(item, dict)]
                    if isinstance(pending_fragments, list)
                    else None
                )
                if isinstance(pending, dict) and pending.get("optimized_resume_data"):
                    assistant = _save_assistant_message(
                        db,
                        session,
                        user,
                        resume,
                        reply,
                        list(pending.get("suggestions") or []),
                        pending.get("optimized_resume_data"),
                        tool_trace,
                        pending_questions=pending_questions,
                        timing=timing,
                        pending_info_fragments=pending_info_fragments,
                    )
                else:
                    assistant = _save_assistant_message(
                        db,
                        session,
                        user,
                        resume,
                        reply,
                        [str(item.get("title") or "信息") for item in (pending_info_fragments or [])],
                        None,
                        tool_trace,
                        pending_questions=pending_questions,
                        timing=timing,
                        pending_info_fragments=pending_info_fragments,
                    )
                # 窗口外积压够了就在后台压缩成滚动摘要（下轮生效），不阻塞本回合。
                # 计数失败只丢一次调度，不能把已收完的回复变成 error 事件。
                try:
                    _schedule_chat_summary(
                        db,
                        session,
                        context_limit,
                        model_config.model_ref if model_config else None,
                    )
                except Exception:
                    logger.warning("schedule chat summary failed", exc_info=True)
                yield {
                    "type": "result",
                    "data": {
                        "assistant_message": assistant.model_dump(mode="json"),
                        "user_message_id": getattr(user_message, "id", None),
                    },
                }
            else:
                yield event
    except AppException as exc:
        yield {"type": "error", "message": exc.message, "code": exc.code}
    except Exception as exc:
        logger.exception("AI 对话流式处理异常 user_id=%s resume_id=%s", user.id, resume.id)
        if settings.debug_enabled:
            detail = str(exc).strip()
            message = f"AI 对话处理失败：{detail}" if detail else "AI 对话处理失败，请稍后重试"
        else:
            message = "AI 对话处理失败，请稍后重试"
        yield {"type": "error", "message": message}


async def _run_stream_with_db(
    user: User | int,
    resume: Resume | int,
    db_factory: Callable[[], Session],
    runner: Callable[[Session, User, Resume], AsyncIterator[dict[str, Any]]],
) -> AsyncIterator[dict[str, Any]]:
    """生产入口传原始 id，在生成器自持的会话里现查实体，避免请求级 Session 提前关闭；同时兼容单测直传对象。"""
    db = db_factory()
    try:
        resolved_user = db.get(User, user) if isinstance(user, int) else user
        resolved_resume = db.get(Resume, resume) if isinstance(resume, int) else resume
        if resolved_user is None or resolved_resume is None:
            yield {"type": "error", "message": "用户或简历不存在"}
            return
        async for event in runner(db, resolved_user, resolved_resume):
            yield event
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


async def _prepare_turn_model(
    db: Session,
    user: User,
    model_config_id: int | None,
    user_model_id: int | None,
    attachments: list[dict[str, Any]] | None,
) -> tuple[Any, dict[str, Any] | None, list[dict[str, Any]], str | None]:
    """解析本轮模型配置、BYOK/技能覆盖、图片能力守卫与积分预检。"""
    model_config = _resolve_turn_model_config(db, user, model_config_id)
    model_override, skills = _resolve_user_ai(db, user.id, user_model_id)
    supports_images = bool(model_override and model_override.get("supports_image")) or capability_supports_images(
        await get_catalog_capabilities(), model_config.model_ref if model_config else None
    )
    image_issue = _reject_turn_images(model_config, supports_images, _turn_image_attachments(attachments))
    if image_issue:
        return model_config, model_override, skills, image_issue
    _precheck_turn_points(db, user, model_config, byok_active=bool(model_override))
    return model_config, model_override, skills, None


async def stream_ai_service_chat(
    user: User | int,
    resume: Resume | int,
    content: str,
    attachments: list[dict[str, Any]] | None = None,
    model_config_id: int | None = None,
    session_id: int | None = None,
    user_model_id: int | None = None,
    *,
    db_factory: Callable[[], Session] = SessionLocal,
) -> AsyncIterator[dict[str, Any]]:
    """Stream a chat turn backed by the Node AI service."""
    async for event in _run_stream_with_db(
        user,
        resume,
        db_factory,
        lambda db, u, r: _stream_chat_turn(
            db, u, r, content, attachments, model_config_id, session_id, user_model_id
        ),
    ):
        yield event


async def _stream_chat_turn(
    db: Session,
    user: User,
    resume: Resume,
    content: str,
    attachments: list[dict[str, Any]] | None = None,
    model_config_id: int | None = None,
    session_id: int | None = None,
    user_model_id: int | None = None,
) -> AsyncIterator[dict[str, Any]]:
    message = (content or "").strip()
    if not message:
        yield {"type": "error", "message": "请输入要咨询的问题"}
        return

    # 附件归属与总量预算必须在落库前校验，避免 413 留下孤儿用户消息。
    attachments = _sanitize_attachments(db, user.id, attachments)
    budget_issue = _attachment_budget_issue(db, user.id, attachments)
    if budget_issue:
        yield {"type": "error", "message": budget_issue}
        return

    model_config, model_override, skills, image_issue = await _prepare_turn_model(
        db, user, model_config_id, user_model_id, attachments
    )
    if image_issue:
        yield {"type": "error", "message": image_issue}
        return

    session = get_or_create_chat_session(db, user.id, resume.id, session_id)
    # 首条消息给未命名会话起标题（必须在插入本条之前判定「有没有历史回合」）。
    if _maybe_apply_auto_title(db, session, message):
        db.add(session)
        db.commit()
    user_message = AiChatMessage(
        session_id=session.id,
        user_id=user.id,
        resume_id=resume.id,
        role="user",
        content=message,
        attachments=attachments or [],
        suggestions=[],
        optimized_resume_data=None,
    )
    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    async for event in _stream_ai_service_reply(
        db, user, resume, session, user_message, model_config, model_override, skills
    ):
        yield event


async def stream_ai_service_regenerate(
    user: User | int,
    resume: Resume | int,
    message_id: int,
    override_content: str | None = None,
    override_attachments: list[dict[str, Any]] | None = None,
    model_config_id: int | None = None,
    session_id: int | None = None,
    user_model_id: int | None = None,
    *,
    db_factory: Callable[[], Session] = SessionLocal,
) -> AsyncIterator[dict[str, Any]]:
    """Regenerate the reply to a user message via the Node AI service (ticket 09)."""
    async for event in _run_stream_with_db(
        user,
        resume,
        db_factory,
        lambda db, u, r: _regenerate_turn(
            db, u, r, message_id, override_content, override_attachments, model_config_id, session_id, user_model_id
        ),
    ):
        yield event


async def _regenerate_turn(
    db: Session,
    user: User,
    resume: Resume,
    message_id: int,
    override_content: str | None = None,
    override_attachments: list[dict[str, Any]] | None = None,
    model_config_id: int | None = None,
    session_id: int | None = None,
    user_model_id: int | None = None,
) -> AsyncIterator[dict[str, Any]]:
    user_message = db.get(AiChatMessage, message_id)
    if (
        not user_message
        or user_message.user_id != user.id
        or user_message.resume_id != resume.id
        or user_message.role != "user"
    ):
        yield {"type": "error", "message": "只能重新生成自己的用户消息"}
        return
    if session_id is not None and user_message.session_id != session_id:
        yield {"type": "error", "message": "这条消息不属于当前会话"}
        return

    applying_overrides = override_content is not None or override_attachments is not None
    next_content = ""
    next_attachments: list[dict[str, Any]] = []
    if applying_overrides:
        next_content = (override_content if override_content is not None else user_message.content or "").strip()
        next_attachments = _sanitize_attachments(
            db,
            user.id,
            override_attachments if override_attachments is not None else (user_message.attachments or []),
        )
        if not next_content and not next_attachments:
            yield {"type": "error", "message": "重新生成内容不能为空"}
            return
        budget_issue = _attachment_budget_issue(db, user.id, next_attachments)
        if budget_issue:
            yield {"type": "error", "message": budget_issue}
            return

    # 守卫与点数预检必须先于删除：失败不能连带把后面的消息历史丢掉。
    effective_attachments = next_attachments if applying_overrides else (user_message.attachments or [])
    model_config, model_override, skills, image_issue = await _prepare_turn_model(
        db, user, model_config_id, user_model_id, effective_attachments
    )
    if image_issue:
        yield {"type": "error", "message": image_issue}
        return

    if applying_overrides:
        user_message.content = next_content or "请结合我上传的图片分析简历。"
        user_message.attachments = [_attachment_data(item) for item in next_attachments]
        flag_modified(user_message, "attachments")
        db.add(user_message)

    db.execute(
        delete(AiChatMessage).where(
            AiChatMessage.session_id == user_message.session_id,
            AiChatMessage.user_id == user.id,
            AiChatMessage.resume_id == resume.id,
            AiChatMessage.id > user_message.id,
        )
    )
    session = get_or_create_chat_session(db, user.id, resume.id, user_message.session_id)
    session.update_time = datetime.now()
    db.add(session)
    db.commit()
    db.refresh(user_message)

    yield {"type": "start", "data": {"user_message_id": user_message.id}}
    async for event in _stream_ai_service_reply(
        db, user, resume, session, user_message, model_config, model_override, skills, trigger="regenerate"
    ):
        yield event



