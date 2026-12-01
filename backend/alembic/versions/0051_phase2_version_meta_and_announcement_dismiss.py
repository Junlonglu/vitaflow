"""Phase 2: 简历版本快照补齐标题与语言，公告已读表补齐持久化关闭标记。

Revision ID: 0051_version_meta_dismiss
Revises: 0050_performance_indexes
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa


revision = "0051_version_meta_dismiss"
down_revision = "0050_performance_indexes"
branch_labels = None
depends_on = None


def _existing_columns(table_name: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(table_name):
        return set()
    return {col["name"] for col in insp.get_columns(table_name)}


def upgrade() -> None:
    rv_cols = _existing_columns("resume_versions")
    if rv_cols:
        if "resume_title" not in rv_cols:
            op.add_column("resume_versions", sa.Column("resume_title", sa.String(100), nullable=True))
        if "language" not in rv_cols:
            op.add_column("resume_versions", sa.Column("language", sa.String(20), nullable=True))

    ar_cols = _existing_columns("announcement_reads")
    if ar_cols and "dismissed" not in ar_cols:
        op.add_column(
            "announcement_reads",
            sa.Column("dismissed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        )


def downgrade() -> None:
    ar_cols = _existing_columns("announcement_reads")
    if "dismissed" in ar_cols:
        op.drop_column("announcement_reads", "dismissed")

    rv_cols = _existing_columns("resume_versions")
    if "language" in rv_cols:
        op.drop_column("resume_versions", "language")
    if "resume_title" in rv_cols:
        op.drop_column("resume_versions", "resume_title")
