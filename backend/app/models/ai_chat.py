from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import BIGINT_PK, Base


class AiChatSession(Base):
    __tablename__ = "ai_chat_sessions"
    __table_args__ = (Index("ix_ai_chat_sessions_user_resume", "user_id", "resume_id"),)

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    resume_id: Mapped[int] = mapped_column(BigInteger, index=True)
    title: Mapped[str] = mapped_column(String(120), default="AI 简历助手")
    # 置顶：排序时排在所有会话之前，与「最近活动」解耦（用户主动钉住的对话不被新对话顶下去）。
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 滚动摘要压缩：窗口外旧消息的 LLM 摘要 + 覆盖到的最后一条消息 id，
    # 每轮注入系统提示词（# 更早的对话摘要），让长对话保留早期意图与决定。
    context_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary_message_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class AiChatMessage(Base):
    __tablename__ = "ai_chat_messages"
    __table_args__ = (
        Index("ix_ai_chat_messages_session_role_id", "session_id", "role", "id"),
        Index("ix_ai_chat_messages_status_create", "action_status", "create_time"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    resume_id: Mapped[int] = mapped_column(BigInteger, index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    attachments: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    suggestions: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    optimized_resume_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Agent 提议写入信息库的条目（用户确认前只挂在这条消息上，不落信息库）
    pending_info_fragments: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    tool_trace: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # 回合环节耗时（毫秒）：first_token_ms 首字响应 / tool_ms 工具执行合计 /
    # total_ms 整回合；生成回复 = total - tool，由看板推导。
    timing: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    pending_questions: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    action_status: Mapped[str] = mapped_column(String(20), default="none")
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
