"""Phase 4: 新增后台管理员操作审计表 admin_audit_logs。

Revision ID: 0052_admin_audit_logs
Revises: 0051_version_meta_dismiss
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "0052_admin_audit_logs"
down_revision = "0051_version_meta_dismiss"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("admin_audit_logs"):
        return

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("admin_id", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("admin_username", sa.String(64), nullable=False, server_default=""),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=True),
        sa.Column("summary", sa.String(255), nullable=False, server_default=""),
        sa.Column("before_data", sa.JSON(), nullable=True),
        sa.Column("after_data", sa.JSON(), nullable=True),
        sa.Column("create_time", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_admin_audit_logs_admin_id", "admin_audit_logs", ["admin_id"])
    op.create_index("ix_admin_audit_logs_target_id", "admin_audit_logs", ["target_id"])
    op.create_index("ix_admin_audit_logs_create_time", "admin_audit_logs", ["create_time"])
    op.create_index("ix_admin_audit_target_created", "admin_audit_logs", ["target_type", "create_time"])
    op.create_index("ix_admin_audit_action_created", "admin_audit_logs", ["action", "create_time"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("admin_audit_logs"):
        return
    op.drop_table("admin_audit_logs")
