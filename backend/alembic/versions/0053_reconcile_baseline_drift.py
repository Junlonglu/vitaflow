"""reconcile schema drift between squashed 0001..0052 and ORM models"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0053_reconcile_baseline_drift"
down_revision: Union[str, Sequence[str], None] = "0052_admin_audit_logs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _index_names(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {idx["name"] for idx in inspector.get_indexes(table) if idx.get("name")}


def upgrade() -> None:
    # 1. user_ai_audit_logs: 统一索引名为 ORM 定义的 ix_user_ai_audit_logs_create_time
    audit_indexes = _index_names("user_ai_audit_logs")
    if "ix_user_ai_audit_create_time" in audit_indexes:
        op.drop_index("ix_user_ai_audit_create_time", table_name="user_ai_audit_logs")
    if "ix_user_ai_audit_logs_create_time" not in audit_indexes:
        op.create_index(
            op.f("ix_user_ai_audit_logs_create_time"),
            "user_ai_audit_logs",
            ["create_time"],
            unique=False,
        )

    # 2. user_ai_credentials: 补齐旧 0037 迁移遗漏的 is_default 索引
    cred_indexes = _index_names("user_ai_credentials")
    if "ix_user_ai_credentials_is_default" not in cred_indexes:
        op.create_index(
            op.f("ix_user_ai_credentials_is_default"),
            "user_ai_credentials",
            ["is_default"],
            unique=False,
        )

    # 3. 回填潜在 NULL 后将 6 列收紧为 NOT NULL，与 ORM 模型完全对齐
    op.execute(sa.text("UPDATE info_fragments SET summary = '' WHERE summary IS NULL"))
    op.execute(sa.text("UPDATE info_fragments SET search_text = '' WHERE search_text IS NULL"))
    op.execute(sa.text("UPDATE resume_starters SET create_time = CURRENT_TIMESTAMP WHERE create_time IS NULL"))
    op.execute(sa.text("UPDATE resume_starters SET update_time = CURRENT_TIMESTAMP WHERE update_time IS NULL"))
    op.execute(
        sa.text(
            "UPDATE resume_starter_industry_templates SET create_time = CURRENT_TIMESTAMP WHERE create_time IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE resume_starter_industry_templates SET update_time = CURRENT_TIMESTAMP WHERE update_time IS NULL"
        )
    )

    with op.batch_alter_table("info_fragments") as batch_op:
        batch_op.alter_column("summary", existing_type=sa.Text(), nullable=False)
        batch_op.alter_column("search_text", existing_type=sa.Text(), nullable=False)

    with op.batch_alter_table("resume_starters") as batch_op:
        batch_op.alter_column("create_time", existing_type=sa.DateTime(), nullable=False)
        batch_op.alter_column("update_time", existing_type=sa.DateTime(), nullable=False)

    with op.batch_alter_table("resume_starter_industry_templates") as batch_op:
        batch_op.alter_column("create_time", existing_type=sa.DateTime(), nullable=False)
        batch_op.alter_column("update_time", existing_type=sa.DateTime(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("resume_starter_industry_templates") as batch_op:
        batch_op.alter_column("update_time", existing_type=sa.DateTime(), nullable=True)
        batch_op.alter_column("create_time", existing_type=sa.DateTime(), nullable=True)

    with op.batch_alter_table("resume_starters") as batch_op:
        batch_op.alter_column("update_time", existing_type=sa.DateTime(), nullable=True)
        batch_op.alter_column("create_time", existing_type=sa.DateTime(), nullable=True)

    with op.batch_alter_table("info_fragments") as batch_op:
        batch_op.alter_column("search_text", existing_type=sa.Text(), nullable=True)
        batch_op.alter_column("summary", existing_type=sa.Text(), nullable=True)

    cred_indexes = _index_names("user_ai_credentials")
    if "ix_user_ai_credentials_is_default" in cred_indexes:
        op.drop_index(op.f("ix_user_ai_credentials_is_default"), table_name="user_ai_credentials")

    audit_indexes = _index_names("user_ai_audit_logs")
    if "ix_user_ai_audit_logs_create_time" in audit_indexes:
        op.drop_index(op.f("ix_user_ai_audit_logs_create_time"), table_name="user_ai_audit_logs")
    if "ix_user_ai_audit_create_time" not in audit_indexes:
        op.create_index("ix_user_ai_audit_create_time", "user_ai_audit_logs", ["create_time"], unique=False)
