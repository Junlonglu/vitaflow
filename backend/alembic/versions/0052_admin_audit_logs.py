"""baseline schema (squashed from 0001..0052, preserving 0052_admin_audit_logs revision id)"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# 保留 0052_admin_audit_logs 作为基线 revision：存量已升至 0052 的库可直接无痛
# 衔接后续增量迁移，全新库则一次性建齐 26 张表。
revision: str = "0052_admin_audit_logs"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("admin_id", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("admin_username", sa.String(length=64), server_default="", nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=40), nullable=False),
        sa.Column("target_id", sa.String(length=80), nullable=True),
        sa.Column("summary", sa.String(length=255), server_default="", nullable=False),
        sa.Column("before_data", sa.JSON(), nullable=True),
        sa.Column("after_data", sa.JSON(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_audit_action_created", "admin_audit_logs", ["action", "create_time"], unique=False)
    op.create_index(op.f("ix_admin_audit_logs_admin_id"), "admin_audit_logs", ["admin_id"], unique=False)
    op.create_index(op.f("ix_admin_audit_logs_create_time"), "admin_audit_logs", ["create_time"], unique=False)
    op.create_index(op.f("ix_admin_audit_logs_target_id"), "admin_audit_logs", ["target_id"], unique=False)
    op.create_index("ix_admin_audit_target_created", "admin_audit_logs", ["target_type", "create_time"], unique=False)

    op.create_table(
        "ai_agent_traces",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("turn_id", sa.BigInteger(), nullable=True),
        sa.Column("session_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_id", sa.BigInteger(), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("prompt_versions", sa.JSON(), nullable=True),
        sa.Column("events", sa.JSON(), nullable=True),
        sa.Column("event_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_agent_traces_create_time"), "ai_agent_traces", ["create_time"], unique=False)
    op.create_index(op.f("ix_ai_agent_traces_model"), "ai_agent_traces", ["model"], unique=False)
    op.create_index(op.f("ix_ai_agent_traces_outcome"), "ai_agent_traces", ["outcome"], unique=False)
    op.create_index(op.f("ix_ai_agent_traces_resume_id"), "ai_agent_traces", ["resume_id"], unique=False)
    op.create_index(op.f("ix_ai_agent_traces_session_id"), "ai_agent_traces", ["session_id"], unique=False)
    op.create_index(op.f("ix_ai_agent_traces_trace_id"), "ai_agent_traces", ["trace_id"], unique=True)
    op.create_index(op.f("ix_ai_agent_traces_turn_id"), "ai_agent_traces", ["turn_id"], unique=False)
    op.create_index(op.f("ix_ai_agent_traces_user_id"), "ai_agent_traces", ["user_id"], unique=False)

    op.create_table(
        "ai_chat_messages",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("attachments", sa.JSON(), nullable=True),
        sa.Column("suggestions", sa.JSON(), nullable=True),
        sa.Column("optimized_resume_data", sa.JSON(), nullable=True),
        sa.Column("pending_info_fragments", sa.JSON(), nullable=True),
        sa.Column("tool_trace", sa.JSON(), nullable=True),
        sa.Column("timing", sa.JSON(), nullable=True),
        sa.Column("pending_questions", sa.JSON(), nullable=True),
        sa.Column("action_status", sa.String(length=20), server_default="none", nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_chat_messages_resume_id"), "ai_chat_messages", ["resume_id"], unique=False)
    op.create_index(op.f("ix_ai_chat_messages_session_id"), "ai_chat_messages", ["session_id"], unique=False)
    op.create_index("ix_ai_chat_messages_session_role_id", "ai_chat_messages", ["session_id", "role", "id"], unique=False)
    op.create_index("ix_ai_chat_messages_status_create", "ai_chat_messages", ["action_status", "create_time"], unique=False)
    op.create_index(op.f("ix_ai_chat_messages_user_id"), "ai_chat_messages", ["user_id"], unique=False)

    op.create_table(
        "ai_chat_sessions",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("context_summary", sa.Text(), nullable=True),
        sa.Column("summary_message_id", sa.BigInteger(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_chat_sessions_resume_id"), "ai_chat_sessions", ["resume_id"], unique=False)
    op.create_index(op.f("ix_ai_chat_sessions_user_id"), "ai_chat_sessions", ["user_id"], unique=False)
    op.create_index("ix_ai_chat_sessions_user_resume", "ai_chat_sessions", ["user_id", "resume_id"], unique=False)

    op.create_table(
        "ai_model_configs",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("context_messages", sa.Integer(), server_default=sa.text("12"), nullable=False),
        sa.Column("model_ref", sa.String(length=200), nullable=True),
        sa.Column("is_chat_selectable", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("chat_points_per_call", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("chat_points_per_million_input_tokens", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("chat_points_per_million_output_tokens", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_ref", name="uq_ai_model_configs_model_ref"),
    )
    op.create_index(op.f("ix_ai_model_configs_is_active"), "ai_model_configs", ["is_active"], unique=False)

    op.create_table(
        "ai_tasks",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_id", sa.BigInteger(), nullable=True),
        sa.Column("turn_id", sa.BigInteger(), nullable=True),
        sa.Column("turn_slot", sa.Integer(), nullable=True),
        sa.Column("task_type", sa.String(length=50), nullable=False),
        sa.Column("feature", sa.String(length=30), nullable=True),
        sa.Column("input_data", sa.JSON(), nullable=True),
        sa.Column("output_data", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("billing_status", sa.String(length=20), server_default="unbilled", nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("points_used", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("tokens_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("turn_id", "turn_slot", name="uq_ai_tasks_turn_slot"),
    )
    op.create_index(op.f("ix_ai_tasks_billing_status"), "ai_tasks", ["billing_status"], unique=False)
    op.create_index(op.f("ix_ai_tasks_create_time"), "ai_tasks", ["create_time"], unique=False)
    op.create_index(op.f("ix_ai_tasks_expires_at"), "ai_tasks", ["expires_at"], unique=False)
    op.create_index(op.f("ix_ai_tasks_feature"), "ai_tasks", ["feature"], unique=False)
    op.create_index(op.f("ix_ai_tasks_resume_id"), "ai_tasks", ["resume_id"], unique=False)
    op.create_index(op.f("ix_ai_tasks_status"), "ai_tasks", ["status"], unique=False)
    op.create_index("ix_ai_tasks_status_billing", "ai_tasks", ["status", "billing_status"], unique=False)
    op.create_index("ix_ai_tasks_status_expires", "ai_tasks", ["status", "expires_at"], unique=False)
    op.create_index(op.f("ix_ai_tasks_task_type"), "ai_tasks", ["task_type"], unique=False)
    op.create_index(op.f("ix_ai_tasks_turn_id"), "ai_tasks", ["turn_id"], unique=False)
    op.create_index("ix_ai_tasks_user_created", "ai_tasks", ["user_id", "create_time"], unique=False)
    op.create_index(op.f("ix_ai_tasks_user_id"), "ai_tasks", ["user_id"], unique=False)

    op.create_table(
        "announcement_reads",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("announcement_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("dismissed", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("announcement_id", "user_id", name="uq_announcement_read"),
    )
    op.create_index(op.f("ix_announcement_reads_announcement_id"), "announcement_reads", ["announcement_id"], unique=False)
    op.create_index(op.f("ix_announcement_reads_user_id"), "announcement_reads", ["user_id"], unique=False)

    op.create_table(
        "announcements",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("read_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_announcements_created_by"), "announcements", ["created_by"], unique=False)
    op.create_index(op.f("ix_announcements_published_at"), "announcements", ["published_at"], unique=False)
    op.create_index(op.f("ix_announcements_status"), "announcements", ["status"], unique=False)

    op.create_table(
        "app_settings",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_app_settings_key"), "app_settings", ["key"], unique=True)

    op.create_table(
        "export_records",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_id", sa.BigInteger(), nullable=False),
        sa.Column("file_type", sa.String(length=20), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_export_records_create_time", "export_records", ["create_time"], unique=False)
    op.create_index(op.f("ix_export_records_resume_id"), "export_records", ["resume_id"], unique=False)
    op.create_index("ix_export_records_status_create", "export_records", ["status", "create_time"], unique=False)
    op.create_index(op.f("ix_export_records_user_id"), "export_records", ["user_id"], unique=False)

    op.create_table(
        "flow_point_redeem_codes",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("batch_no", sa.String(length=80), nullable=False),
        sa.Column("points", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("price", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("total_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("used_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("ip_once", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("expire_time", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_flow_point_redeem_codes_batch_no"), "flow_point_redeem_codes", ["batch_no"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_codes_code"), "flow_point_redeem_codes", ["code"], unique=True)
    op.create_index(op.f("ix_flow_point_redeem_codes_created_by"), "flow_point_redeem_codes", ["created_by"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_codes_expire_time"), "flow_point_redeem_codes", ["expire_time"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_codes_status"), "flow_point_redeem_codes", ["status"], unique=False)
    op.create_index("ix_redeem_codes_create_time", "flow_point_redeem_codes", ["create_time"], unique=False)

    op.create_table(
        "flow_point_redeem_records",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("code_id", sa.BigInteger(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("points", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("price", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_id", "user_id", name="uq_flow_point_redeem_user"),
    )
    op.create_index(op.f("ix_flow_point_redeem_records_code"), "flow_point_redeem_records", ["code"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_records_code_id"), "flow_point_redeem_records", ["code_id"], unique=False)
    op.create_index("ix_flow_point_redeem_records_code_ip", "flow_point_redeem_records", ["code_id", "ip_address"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_records_create_time"), "flow_point_redeem_records", ["create_time"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_records_ip_address"), "flow_point_redeem_records", ["ip_address"], unique=False)
    op.create_index(op.f("ix_flow_point_redeem_records_user_id"), "flow_point_redeem_records", ["user_id"], unique=False)

    op.create_table(
        "flow_point_rules",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("feature_type", sa.String(length=50), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("points_per_call", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("points_per_1k_tokens", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("points_per_million_tokens", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("points_per_million_input_tokens", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("points_per_million_output_tokens", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_flow_point_rules_feature_type"), "flow_point_rules", ["feature_type"], unique=True)

    op.create_table(
        "flow_point_transactions",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=True),
        sa.Column("feature_type", sa.String(length=50), nullable=False),
        sa.Column("points_delta", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("balance_after", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("tokens_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("description", sa.String(length=255), server_default="", nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_flow_point_transactions_create_time"), "flow_point_transactions", ["create_time"], unique=False)
    op.create_index(op.f("ix_flow_point_transactions_feature_type"), "flow_point_transactions", ["feature_type"], unique=False)
    op.create_index(op.f("ix_flow_point_transactions_task_id"), "flow_point_transactions", ["task_id"], unique=False)
    op.create_index(op.f("ix_flow_point_transactions_user_id"), "flow_point_transactions", ["user_id"], unique=False)
    op.create_index("ix_flow_point_tx_user_created", "flow_point_transactions", ["user_id", "create_time"], unique=False)

    op.create_table(
        "info_fragments",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=24), server_default="custom", nullable=False),
        sa.Column("title", sa.String(length=120), server_default="", nullable=False),
        # 与旧 0039 迁移一致保持 nullable=True，由 0053 迁移统一收敛为 NOT NULL。
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=True),
        sa.Column("fingerprint", sa.String(length=40), server_default="", nullable=False),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("usage_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_used_time", sa.DateTime(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_info_fragments_fingerprint"), "info_fragments", ["fingerprint"], unique=False)
    op.create_index(op.f("ix_info_fragments_kind"), "info_fragments", ["kind"], unique=False)
    op.create_index("ix_info_fragments_user_default", "info_fragments", ["user_id", "kind", "is_default"], unique=False)
    op.create_index(op.f("ix_info_fragments_user_id"), "info_fragments", ["user_id"], unique=False)
    op.create_index("ix_info_fragments_user_kind", "info_fragments", ["user_id", "kind"], unique=False)
    op.create_index("ix_info_fragments_user_updated", "info_fragments", ["user_id", "update_time"], unique=False)

    op.create_table(
        "resume_starter_industry_templates",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("industry_id", sa.String(length=50), nullable=False),
        sa.Column("industry_name", sa.String(length=100), nullable=False),
        sa.Column("industry_description", sa.String(length=255), server_default="", nullable=False),
        sa.Column("default_template_id", sa.String(length=50), server_default="classic", nullable=False),
        sa.Column("note", sa.String(length=255), server_default="", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("is_active", sa.Integer(), server_default=sa.text("1"), nullable=False),
        # 与旧 0025 迁移一致保持 nullable=True，由 0053 迁移统一收敛为 NOT NULL。
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_resume_starter_industry_templates_industry_id"),
        "resume_starter_industry_templates",
        ["industry_id"],
        unique=True,
    )

    op.create_table(
        "resume_starters",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("starter_id", sa.String(length=80), nullable=False),
        sa.Column("industry_id", sa.String(length=50), nullable=False),
        sa.Column("industry_name", sa.String(length=100), nullable=False),
        sa.Column("industry_description", sa.String(length=255), server_default="", nullable=False),
        sa.Column("role_title", sa.String(length=100), nullable=False),
        sa.Column("role_subtitle", sa.String(length=120), server_default="", nullable=False),
        sa.Column("default_template_id", sa.String(length=50), server_default="classic", nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=False),
        sa.Column("focus", sa.JSON(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("is_visible", sa.Integer(), server_default=sa.text("1"), nullable=False),
        # 与旧 0024 迁移一致保持 nullable=True，由 0053 迁移统一收敛为 NOT NULL。
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_resume_starters_industry_id"), "resume_starters", ["industry_id"], unique=False)
    op.create_index(op.f("ix_resume_starters_starter_id"), "resume_starters", ["starter_id"], unique=True)

    op.create_table(
        "resume_templates",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("template_id", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=50), server_default="general", nullable=False),
        sa.Column("preview_image", sa.String(length=500), nullable=True),
        sa.Column("config_schema", sa.JSON(), nullable=True),
        sa.Column("is_pro", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("is_visible", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_resume_templates_template_id"), "resume_templates", ["template_id"], unique=True)

    op.create_table(
        "resume_versions",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("resume_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_title", sa.String(length=100), nullable=True),
        sa.Column("language", sa.String(length=20), nullable=True),
        sa.Column("resume_data", sa.JSON(), nullable=False),
        sa.Column("template_config", sa.JSON(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("revision", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("size_bytes", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resume_versions_resume_created", "resume_versions", ["resume_id", "create_time"], unique=False)
    op.create_index(op.f("ix_resume_versions_resume_id"), "resume_versions", ["resume_id"], unique=False)

    op.create_table(
        "resumes",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("language", sa.String(length=20), server_default="zh-CN", nullable=False),
        sa.Column("resume_data", sa.JSON(), nullable=False),
        sa.Column("template_id", sa.String(length=50), server_default="classic", nullable=False),
        sa.Column("template_config", sa.JSON(), nullable=False),
        sa.Column("share_enabled", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("share_token", sa.String(length=80), nullable=True),
        sa.Column("share_expire_time", sa.DateTime(), nullable=True),
        sa.Column("share_created_time", sa.DateTime(), nullable=True),
        sa.Column("share_mask_sensitive", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("revision", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("create_by", sa.BigInteger(), nullable=True),
        sa.Column("update_by", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "request_id", name="uq_resumes_user_request"),
    )
    op.create_index("ix_resumes_share_created_time", "resumes", ["share_created_time"], unique=False)
    op.create_index(op.f("ix_resumes_share_enabled"), "resumes", ["share_enabled"], unique=False)
    op.create_index(op.f("ix_resumes_share_expire_time"), "resumes", ["share_expire_time"], unique=False)
    op.create_index(op.f("ix_resumes_share_token"), "resumes", ["share_token"], unique=True)
    op.create_index("ix_resumes_update_time", "resumes", ["update_time"], unique=False)
    op.create_index("ix_resumes_user_created", "resumes", ["user_id", "create_time"], unique=False)
    op.create_index(op.f("ix_resumes_user_id"), "resumes", ["user_id"], unique=False)

    op.create_table(
        "uploaded_files",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("file_type", sa.String(length=50), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("object_name", sa.String(length=500), nullable=False),
        sa.Column("file_url", sa.String(length=500), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_uploaded_files_user_id"), "uploaded_files", ["user_id"], unique=False)
    op.create_index("ix_uploaded_files_user_type_create", "uploaded_files", ["user_id", "file_type", "create_time"], unique=False)

    op.create_table(
        "user_ai_audit_logs",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("credential_id", sa.BigInteger(), nullable=True),
        sa.Column("label", sa.String(length=120), server_default="", nullable=False),
        sa.Column("detail", sa.String(length=255), server_default="", nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    # 与旧 0038 迁移一致保持 ix_user_ai_audit_create_time，由 0053 统一更名为模型索引名。
    op.create_index("ix_user_ai_audit_create_time", "user_ai_audit_logs", ["create_time"], unique=False)
    op.create_index("ix_user_ai_audit_user_id", "user_ai_audit_logs", ["user_id", "id"], unique=False)

    op.create_table(
        "user_ai_credentials",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("provider_label", sa.String(length=60), server_default="", nullable=False),
        sa.Column("base_url", sa.String(length=255), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("api_key_encrypted", sa.Text(), nullable=False),
        sa.Column("api_key_masked", sa.String(length=40), server_default="", nullable=False),
        sa.Column("context_window", sa.Integer(), server_default=sa.text("128000"), nullable=False),
        sa.Column("max_tokens", sa.Integer(), server_default=sa.text("8192"), nullable=False),
        sa.Column("supports_image", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("reasoning_effort", sa.String(length=20), server_default="off", nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_verified_time", sa.DateTime(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_ai_credentials_enabled"), "user_ai_credentials", ["enabled"], unique=False)
    # 与旧 0037 迁移一致暂不建 is_default 索引，由 0053 迁移补齐。
    op.create_index("ix_user_ai_credentials_user_id", "user_ai_credentials", ["user_id"], unique=False)

    op.create_table(
        "user_feedbacks",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("category", sa.String(length=50), server_default="suggestion", nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("contact", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("admin_reply", sa.Text(), nullable=True),
        sa.Column("reply_time", sa.DateTime(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "request_id", name="uq_user_feedbacks_user_request"),
    )
    op.create_index(op.f("ix_user_feedbacks_category"), "user_feedbacks", ["category"], unique=False)
    op.create_index(op.f("ix_user_feedbacks_create_time"), "user_feedbacks", ["create_time"], unique=False)
    op.create_index(op.f("ix_user_feedbacks_status"), "user_feedbacks", ["status"], unique=False)
    op.create_index(op.f("ix_user_feedbacks_user_id"), "user_feedbacks", ["user_id"], unique=False)

    op.create_table(
        "user_skills",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("description", sa.String(length=255), server_default="", nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "slug", name="uq_user_skills_user_slug"),
    )
    op.create_index(op.f("ix_user_skills_enabled"), "user_skills", ["enabled"], unique=False)
    op.create_index(op.f("ix_user_skills_user_id"), "user_skills", ["user_id"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("role", sa.String(length=20), server_default="user", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("flow_points", sa.Numeric(precision=14, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("register_ip", sa.String(length=64), nullable=True),
        sa.Column("last_login_ip", sa.String(length=64), nullable=True),
        sa.Column("last_login_time", sa.DateTime(), nullable=True),
        sa.Column("create_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("update_time", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_create_time", "users", ["create_time"], unique=False)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"], unique=False)
    op.create_index("ix_users_status", "users", ["status"], unique=False)
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_index("ix_users_status", table_name="users")
    op.drop_index("ix_users_role", table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_index("ix_users_create_time", table_name="users")
    op.drop_table("users")
    op.drop_index(op.f("ix_user_skills_user_id"), table_name="user_skills")
    op.drop_index(op.f("ix_user_skills_enabled"), table_name="user_skills")
    op.drop_table("user_skills")
    op.drop_index(op.f("ix_user_feedbacks_user_id"), table_name="user_feedbacks")
    op.drop_index(op.f("ix_user_feedbacks_status"), table_name="user_feedbacks")
    op.drop_index(op.f("ix_user_feedbacks_create_time"), table_name="user_feedbacks")
    op.drop_index(op.f("ix_user_feedbacks_category"), table_name="user_feedbacks")
    op.drop_table("user_feedbacks")
    op.drop_index("ix_user_ai_credentials_user_id", table_name="user_ai_credentials")
    op.drop_index(op.f("ix_user_ai_credentials_enabled"), table_name="user_ai_credentials")
    op.drop_table("user_ai_credentials")
    op.drop_index("ix_user_ai_audit_user_id", table_name="user_ai_audit_logs")
    op.drop_index("ix_user_ai_audit_create_time", table_name="user_ai_audit_logs")
    op.drop_table("user_ai_audit_logs")
    op.drop_index("ix_uploaded_files_user_type_create", table_name="uploaded_files")
    op.drop_index(op.f("ix_uploaded_files_user_id"), table_name="uploaded_files")
    op.drop_table("uploaded_files")
    op.drop_index(op.f("ix_resumes_user_id"), table_name="resumes")
    op.drop_index("ix_resumes_user_created", table_name="resumes")
    op.drop_index("ix_resumes_update_time", table_name="resumes")
    op.drop_index(op.f("ix_resumes_share_token"), table_name="resumes")
    op.drop_index(op.f("ix_resumes_share_expire_time"), table_name="resumes")
    op.drop_index(op.f("ix_resumes_share_enabled"), table_name="resumes")
    op.drop_index("ix_resumes_share_created_time", table_name="resumes")
    op.drop_table("resumes")
    op.drop_index(op.f("ix_resume_versions_resume_id"), table_name="resume_versions")
    op.drop_index("ix_resume_versions_resume_created", table_name="resume_versions")
    op.drop_table("resume_versions")
    op.drop_index(op.f("ix_resume_templates_template_id"), table_name="resume_templates")
    op.drop_table("resume_templates")
    op.drop_index(op.f("ix_resume_starters_starter_id"), table_name="resume_starters")
    op.drop_index(op.f("ix_resume_starters_industry_id"), table_name="resume_starters")
    op.drop_table("resume_starters")
    op.drop_index(op.f("ix_resume_starter_industry_templates_industry_id"), table_name="resume_starter_industry_templates")
    op.drop_table("resume_starter_industry_templates")
    op.drop_index("ix_info_fragments_user_updated", table_name="info_fragments")
    op.drop_index("ix_info_fragments_user_kind", table_name="info_fragments")
    op.drop_index(op.f("ix_info_fragments_user_id"), table_name="info_fragments")
    op.drop_index("ix_info_fragments_user_default", table_name="info_fragments")
    op.drop_index(op.f("ix_info_fragments_kind"), table_name="info_fragments")
    op.drop_index(op.f("ix_info_fragments_fingerprint"), table_name="info_fragments")
    op.drop_table("info_fragments")
    op.drop_index("ix_flow_point_tx_user_created", table_name="flow_point_transactions")
    op.drop_index(op.f("ix_flow_point_transactions_user_id"), table_name="flow_point_transactions")
    op.drop_index(op.f("ix_flow_point_transactions_task_id"), table_name="flow_point_transactions")
    op.drop_index(op.f("ix_flow_point_transactions_feature_type"), table_name="flow_point_transactions")
    op.drop_index(op.f("ix_flow_point_transactions_create_time"), table_name="flow_point_transactions")
    op.drop_table("flow_point_transactions")
    op.drop_index(op.f("ix_flow_point_rules_feature_type"), table_name="flow_point_rules")
    op.drop_table("flow_point_rules")
    op.drop_index(op.f("ix_flow_point_redeem_records_user_id"), table_name="flow_point_redeem_records")
    op.drop_index(op.f("ix_flow_point_redeem_records_ip_address"), table_name="flow_point_redeem_records")
    op.drop_index(op.f("ix_flow_point_redeem_records_create_time"), table_name="flow_point_redeem_records")
    op.drop_index("ix_flow_point_redeem_records_code_ip", table_name="flow_point_redeem_records")
    op.drop_index(op.f("ix_flow_point_redeem_records_code_id"), table_name="flow_point_redeem_records")
    op.drop_index(op.f("ix_flow_point_redeem_records_code"), table_name="flow_point_redeem_records")
    op.drop_table("flow_point_redeem_records")
    op.drop_index("ix_redeem_codes_create_time", table_name="flow_point_redeem_codes")
    op.drop_index(op.f("ix_flow_point_redeem_codes_status"), table_name="flow_point_redeem_codes")
    op.drop_index(op.f("ix_flow_point_redeem_codes_expire_time"), table_name="flow_point_redeem_codes")
    op.drop_index(op.f("ix_flow_point_redeem_codes_created_by"), table_name="flow_point_redeem_codes")
    op.drop_index(op.f("ix_flow_point_redeem_codes_code"), table_name="flow_point_redeem_codes")
    op.drop_index(op.f("ix_flow_point_redeem_codes_batch_no"), table_name="flow_point_redeem_codes")
    op.drop_table("flow_point_redeem_codes")
    op.drop_index(op.f("ix_export_records_user_id"), table_name="export_records")
    op.drop_index("ix_export_records_status_create", table_name="export_records")
    op.drop_index(op.f("ix_export_records_resume_id"), table_name="export_records")
    op.drop_index("ix_export_records_create_time", table_name="export_records")
    op.drop_table("export_records")
    op.drop_index(op.f("ix_app_settings_key"), table_name="app_settings")
    op.drop_table("app_settings")
    op.drop_index(op.f("ix_announcements_status"), table_name="announcements")
    op.drop_index(op.f("ix_announcements_published_at"), table_name="announcements")
    op.drop_index(op.f("ix_announcements_created_by"), table_name="announcements")
    op.drop_table("announcements")
    op.drop_index(op.f("ix_announcement_reads_user_id"), table_name="announcement_reads")
    op.drop_index(op.f("ix_announcement_reads_announcement_id"), table_name="announcement_reads")
    op.drop_table("announcement_reads")
    op.drop_index(op.f("ix_ai_tasks_user_id"), table_name="ai_tasks")
    op.drop_index("ix_ai_tasks_user_created", table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_turn_id"), table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_task_type"), table_name="ai_tasks")
    op.drop_index("ix_ai_tasks_status_expires", table_name="ai_tasks")
    op.drop_index("ix_ai_tasks_status_billing", table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_status"), table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_resume_id"), table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_feature"), table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_expires_at"), table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_create_time"), table_name="ai_tasks")
    op.drop_index(op.f("ix_ai_tasks_billing_status"), table_name="ai_tasks")
    op.drop_table("ai_tasks")
    op.drop_index(op.f("ix_ai_model_configs_is_active"), table_name="ai_model_configs")
    op.drop_table("ai_model_configs")
    op.drop_index("ix_ai_chat_sessions_user_resume", table_name="ai_chat_sessions")
    op.drop_index(op.f("ix_ai_chat_sessions_user_id"), table_name="ai_chat_sessions")
    op.drop_index(op.f("ix_ai_chat_sessions_resume_id"), table_name="ai_chat_sessions")
    op.drop_table("ai_chat_sessions")
    op.drop_index(op.f("ix_ai_chat_messages_user_id"), table_name="ai_chat_messages")
    op.drop_index("ix_ai_chat_messages_status_create", table_name="ai_chat_messages")
    op.drop_index("ix_ai_chat_messages_session_role_id", table_name="ai_chat_messages")
    op.drop_index(op.f("ix_ai_chat_messages_session_id"), table_name="ai_chat_messages")
    op.drop_index(op.f("ix_ai_chat_messages_resume_id"), table_name="ai_chat_messages")
    op.drop_table("ai_chat_messages")
    op.drop_index(op.f("ix_ai_agent_traces_user_id"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_turn_id"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_trace_id"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_session_id"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_resume_id"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_outcome"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_model"), table_name="ai_agent_traces")
    op.drop_index(op.f("ix_ai_agent_traces_create_time"), table_name="ai_agent_traces")
    op.drop_table("ai_agent_traces")
    op.drop_index("ix_admin_audit_target_created", table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_target_id"), table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_create_time"), table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_admin_id"), table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_action_created", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")
