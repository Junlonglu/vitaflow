from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, DateTime, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AiModelConfig(Base):
    """一个目录模型（或路由组）一行：定价 + 是否上架 + 是否为默认。

    以前叫「模型策略」，同一个模型可以建多条，只有排序最前的那条参与计费；
    现在 ``model_ref`` 唯一（0041 迁移），一行就是一份定价。
    """

    __tablename__ = "ai_model_configs"
    __table_args__ = (UniqueConstraint("model_ref", name="uq_ai_model_configs_model_ref"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), default="默认模型")
    context_messages: Mapped[int] = mapped_column(Integer, default=12)
    # 模型引用（"provider/model"，指向 AI 服务模型目录 models.json 里的模型，
    # ADR-0005）：代理按它把每轮对话路由到正确模型，计费也按它归集。
    model_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_chat_selectable: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=100)
    chat_points_per_call: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    chat_points_per_million_input_tokens: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    chat_points_per_million_output_tokens: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class FlowPointRule(Base):
    __tablename__ = "flow_point_rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    feature_type: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(80))
    points_per_call: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    points_per_1k_tokens: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    points_per_million_tokens: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    points_per_million_input_tokens: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    points_per_million_output_tokens: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class FlowPointTransaction(Base):
    __tablename__ = "flow_point_transactions"
    # 点数流水页与对账都是「按用户取最近 N 条」，单列 user_id 索引会把每次
    # 翻页变成一次回表排序（RF-061）。
    __table_args__ = (Index("ix_flow_point_tx_user_created", "user_id", "create_time"),)

    # SQLite 只对 INTEGER PRIMARY KEY 自增，BIGINT 主键插入必失败。单测里要跑
    # 真实的「写流水」路径（退款、发放），所以在这里声明 sqlite 变体；生产
    # MySQL 的列类型不变，仍是 BIGINT。
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    task_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    feature_type: Mapped[str] = mapped_column(String(50), index=True)
    points_delta: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str] = mapped_column(String(255), default="")
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class FlowPointRedeemCode(Base):
    __tablename__ = "flow_point_redeem_codes"
    __table_args__ = (Index("ix_redeem_codes_create_time", "create_time"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    batch_no: Mapped[str] = mapped_column(String(80), index=True)
    points: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    total_count: Mapped[int] = mapped_column(Integer, default=1)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    ip_once: Mapped[bool] = mapped_column(Boolean, default=False)
    expire_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    created_by: Mapped[int] = mapped_column(BigInteger, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class FlowPointRedeemRecord(Base):
    __tablename__ = "flow_point_redeem_records"
    __table_args__ = (
        UniqueConstraint("code_id", "user_id", name="uq_flow_point_redeem_user"),
        Index("ix_flow_point_redeem_records_code_ip", "code_id", "ip_address"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code_id: Mapped[int] = mapped_column(BigInteger, index=True)
    code: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    points: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class AppSetting(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    value: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class UserFeedback(Base):
    __tablename__ = "user_feedbacks"
    # 反馈是「提交一次」的动作：重复提交（双击/重试）不该产生两条工单。
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_user_feedbacks_user_request"),)

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category: Mapped[str] = mapped_column(String(50), default="general", index=True)
    content: Mapped[str] = mapped_column(Text)
    contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    reply_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    update_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
