from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, DateTime, Index, JSON, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import BIGINT_PK, Base


class AdminAuditLog(Base):
    """后台管理员写操作审计日志。

    不设物理外键（遵循项目约定），即使管理员账号或目标实体后续被删除，
    审计事实依然可回溯；before_data / after_data 保留精简快照用于对比。
    """

    __tablename__ = "admin_audit_logs"
    __table_args__ = (
        Index("ix_admin_audit_target_created", "target_type", "create_time"),
        Index("ix_admin_audit_action_created", "action", "create_time"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    admin_id: Mapped[int] = mapped_column(BigInteger, index=True, default=0, server_default=text("0"))
    admin_username: Mapped[str] = mapped_column(String(64), default="", server_default="")
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    summary: Mapped[str] = mapped_column(String(255), default="", server_default="")
    before_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    after_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
