from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.ai_chat import AiChatMessage, AiChatSession
from app.models.resume import Resume
from app.schemas.ai_chat import AiChatMessageOut
from app.services.ai_chat.common import _message_out

DEFAULT_CHAT_SESSION_TITLE = "新对话"
# 历史遗留的默认标题：这些标题仍视为「未命名」，首条用户消息会覆盖成自动标题。
_PLACEHOLDER_SESSION_TITLES = {"", DEFAULT_CHAT_SESSION_TITLE, "AI 简历助手"}
_AUTO_SESSION_TITLE_LENGTH = 24
_SESSION_PREVIEW_LENGTH = 60
# 会话搜索：关键词最长 60 字，一次最多返回 20 条（侧栏面板只做快速跳转）。
_CHAT_SEARCH_KEYWORD_LENGTH = 60
_CHAT_SEARCH_LIMIT = 20


def _session_title(value: str | None) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:120]


def _auto_session_title(content: str | None) -> str:
    text = re.sub(r"\s+", " ", str(content or "")).strip()
    if not text:
        return ""
    return text if len(text) <= _AUTO_SESSION_TITLE_LENGTH else text[:_AUTO_SESSION_TITLE_LENGTH] + "…"


def chat_session_data(session: AiChatSession, message_count: int = 0, last_message: str = "") -> dict[str, Any]:
    return {
        "id": session.id,
        "resume_id": session.resume_id,
        "title": session.title or DEFAULT_CHAT_SESSION_TITLE,
        "message_count": message_count,
        "last_message": last_message,
        "is_pinned": bool(getattr(session, "is_pinned", False)),
        "create_time": session.create_time,
        "update_time": session.update_time,
    }


def _session_payloads(db: Session, sessions: list[AiChatSession]) -> list[dict[str, Any]]:
    """给一批会话补上「消息条数 + 最后一条预览」（一次聚合 + 一次按 id 查内容，避免 N+1）。"""
    if not sessions:
        return []

    session_ids = [item.id for item in sessions]
    stats = {
        row[0]: (int(row[1] or 0), row[2])
        for row in db.execute(
            select(
                AiChatMessage.session_id,
                func.count(AiChatMessage.id),
                func.max(AiChatMessage.id),
            )
            .where(AiChatMessage.session_id.in_(session_ids))
            .group_by(AiChatMessage.session_id)
        ).all()
    }
    last_ids = [last_id for _, last_id in stats.values() if last_id is not None]
    previews = (
        {
            row[0]: re.sub(r"\s+", " ", str(row[1] or "")).strip()[:_SESSION_PREVIEW_LENGTH]
            for row in db.execute(
                select(AiChatMessage.id, AiChatMessage.content).where(AiChatMessage.id.in_(last_ids))
            ).all()
        }
        if last_ids
        else {}
    )

    result: list[dict[str, Any]] = []
    for session in sessions:
        count, last_id = stats.get(session.id, (0, None))
        result.append(chat_session_data(session, count, previews.get(last_id, "") if last_id else ""))
    return result


def list_chat_sessions(db: Session, user_id: int, resume_id: int) -> list[dict[str, Any]]:
    """List the caller's sessions of one resume: pinned first, then newest activity."""
    sessions = list(
        db.scalars(
            select(AiChatSession)
            .where(AiChatSession.user_id == user_id, AiChatSession.resume_id == resume_id)
            .order_by(
                AiChatSession.is_pinned.desc(),
                AiChatSession.update_time.desc(),
                AiChatSession.id.desc(),
            )
        )
    )
    return _session_payloads(db, sessions)


def _search_like_pattern(keyword: str | None) -> str:
    """把用户输入转成 LIKE 模式，转义 ``%`` / ``_`` / ``\\``。"""
    text = re.sub(r"\s+", " ", str(keyword or "")).strip()[:_CHAT_SEARCH_KEYWORD_LENGTH]
    if not text:
        return ""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_chat_sessions(
    db: Session, user_id: int, keyword: str | None, limit: int = _CHAT_SEARCH_LIMIT
) -> list[dict[str, Any]]:
    """跨简历搜会话：命中标题或任意一条消息内容，结果附带 resume_title。"""
    pattern = _search_like_pattern(keyword)
    if not pattern:
        return []

    matched_message = (
        select(AiChatMessage.id)
        .where(
            AiChatMessage.session_id == AiChatSession.id,
            AiChatMessage.user_id == user_id,
            AiChatMessage.content.like(pattern, escape="\\"),
        )
        .exists()
    )
    rows = db.execute(
        select(AiChatSession, Resume.title)
        .join(Resume, Resume.id == AiChatSession.resume_id)
        .where(
            AiChatSession.user_id == user_id,
            Resume.user_id == user_id,
            or_(AiChatSession.title.like(pattern, escape="\\"), matched_message),
        )
        .order_by(
            AiChatSession.is_pinned.desc(),
            AiChatSession.update_time.desc(),
            AiChatSession.id.desc(),
        )
        .limit(max(1, min(int(limit or _CHAT_SEARCH_LIMIT), _CHAT_SEARCH_LIMIT)))
    ).all()

    sessions = [row[0] for row in rows]
    resume_titles = {row[0].id: row[1] for row in rows}
    payloads = _session_payloads(db, sessions)
    for payload in payloads:
        payload["resume_title"] = resume_titles.get(payload["id"]) or ""
    return payloads


def create_chat_session(
    db: Session, user_id: int, resume_id: int, title: str | None = None
) -> AiChatSession:
    session = AiChatSession(
        user_id=user_id,
        resume_id=resume_id,
        title=_session_title(title) or DEFAULT_CHAT_SESSION_TITLE,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_chat_session(db: Session, user_id: int, resume_id: int, session_id: int) -> AiChatSession:
    session = db.get(AiChatSession, session_id)
    if not session or session.user_id != user_id or session.resume_id != resume_id:
        raise AppException("会话不存在", 404)
    return session


def rename_chat_session(
    db: Session, user_id: int, resume_id: int, session_id: int, title: str
) -> AiChatSession:
    session = get_chat_session(db, user_id, resume_id, session_id)
    next_title = _session_title(title)
    if not next_title:
        raise AppException("会话标题不能为空", 400)
    session.title = next_title
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def set_chat_session_pinned(
    db: Session, user_id: int, resume_id: int, session_id: int, is_pinned: bool
) -> AiChatSession:
    session = get_chat_session(db, user_id, resume_id, session_id)
    session.is_pinned = bool(is_pinned)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def delete_chat_session(db: Session, user_id: int, resume_id: int, session_id: int) -> None:
    session = get_chat_session(db, user_id, resume_id, session_id)
    db.execute(
        delete(AiChatMessage).where(
            AiChatMessage.session_id == session.id, AiChatMessage.user_id == user_id
        )
    )
    db.delete(session)
    db.commit()


def _maybe_apply_auto_title(db: Session, session: AiChatSession, content: str | None) -> bool:
    """首条用户消息给未命名会话起标题，已手工命名或已有用户消息时不覆盖。"""
    if _session_title(session.title) not in _PLACEHOLDER_SESSION_TITLES:
        return False
    user_turns = db.scalar(
        select(func.count())
        .select_from(AiChatMessage)
        .where(AiChatMessage.session_id == session.id, AiChatMessage.role == "user")
    )
    if user_turns:
        return False
    title = _auto_session_title(content)
    if not title:
        return False
    session.title = title
    return True


def get_or_create_chat_session(
    db: Session, user_id: int, resume_id: int, session_id: int | None = None
) -> AiChatSession:
    if session_id is not None:
        return get_chat_session(db, user_id, resume_id, session_id)
    session = db.scalar(
        select(AiChatSession)
        .where(AiChatSession.user_id == user_id, AiChatSession.resume_id == resume_id)
        .order_by(AiChatSession.update_time.desc(), AiChatSession.id.desc())
    )
    if session:
        return session
    return create_chat_session(db, user_id, resume_id)


def list_chat_messages(
    db: Session,
    user_id: int,
    resume_id: int,
    limit: int = 80,
    after_id: int | None = None,
    session_id: int | None = None,
) -> list[AiChatMessageOut]:
    session = get_or_create_chat_session(db, user_id, resume_id, session_id)
    query = select(AiChatMessage).where(AiChatMessage.session_id == session.id, AiChatMessage.user_id == user_id)
    if after_id is not None:
        query = query.where(AiChatMessage.id > after_id)
    messages = list(db.scalars(query.order_by(AiChatMessage.id.desc()).limit(limit)))
    return [_message_out(message) for message in reversed(messages)]


def clear_chat_messages(
    db: Session, user_id: int, resume_id: int, session_id: int | None = None
) -> None:
    session = get_or_create_chat_session(db, user_id, resume_id, session_id)
    db.execute(delete(AiChatMessage).where(AiChatMessage.session_id == session.id, AiChatMessage.user_id == user_id))
    session.context_summary = None
    session.summary_message_id = None
    session.update_time = datetime.now()
    db.add(session)
    db.commit()
