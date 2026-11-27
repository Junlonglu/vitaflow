"""高频查询与清扫器补齐组合索引。

覆盖：
- ai_chat_messages: (session_id, role, id) 与 (action_status, create_time)
- ai_chat_sessions: (user_id, resume_id)
- ai_tasks: (status, expires_at) 与 (status, billing_status)
- export_records: (create_time) 与 (status, create_time)
- uploaded_files: (user_id, file_type, create_time)
- resumes: (update_time) 与 (share_created_time)
- flow_point_redeem_codes: (create_time)
- users: (create_time)

Revision ID: 0050_performance_indexes
Revises: 0049_basic_default
Create Date: 2026-11-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0050_performance_indexes"
down_revision = "0049_basic_default"
branch_labels = None
depends_on = None


_INDEXES: list[tuple[str, str, list[str]]] = [
    ("ix_ai_chat_messages_session_role_id", "ai_chat_messages", ["session_id", "role", "id"]),
    ("ix_ai_chat_messages_status_create", "ai_chat_messages", ["action_status", "create_time"]),
    ("ix_ai_chat_sessions_user_resume", "ai_chat_sessions", ["user_id", "resume_id"]),
    ("ix_ai_tasks_status_expires", "ai_tasks", ["status", "expires_at"]),
    ("ix_ai_tasks_status_billing", "ai_tasks", ["status", "billing_status"]),
    ("ix_export_records_create_time", "export_records", ["create_time"]),
    ("ix_export_records_status_create", "export_records", ["status", "create_time"]),
    ("ix_uploaded_files_user_type_create", "uploaded_files", ["user_id", "file_type", "create_time"]),
    ("ix_resumes_update_time", "resumes", ["update_time"]),
    ("ix_resumes_share_created_time", "resumes", ["share_created_time"]),
    ("ix_redeem_codes_create_time", "flow_point_redeem_codes", ["create_time"]),
    ("ix_users_create_time", "users", ["create_time"]),
]


def _existing_indexes(table_name: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(table_name):
        return set()
    return {idx["name"] for idx in insp.get_indexes(table_name) if idx.get("name")}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for name, table_name, columns in _INDEXES:
        if not insp.has_table(table_name):
            continue
        if name in _existing_indexes(table_name):
            continue
        op.create_index(name, table_name, columns)


def downgrade() -> None:
    for name, table_name, _ in reversed(_INDEXES):
        if name not in _existing_indexes(table_name):
            continue
        try:
            op.drop_index(name, table_name=table_name)
        except Exception:
            pass
