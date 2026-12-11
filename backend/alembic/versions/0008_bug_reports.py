"""Add bug_reports table for user & classroom feedback tracking."""

import sqlalchemy as sa
from alembic import op

revision = "0008_bug_reports"
down_revision = "0007_multi_account"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "bug_reports",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reporter_username", sa.String(64), nullable=False, server_default="anonymous"),
        sa.Column("title", sa.String(140), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("page_path", sa.String(120), nullable=False, server_default="/"),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bug_reports_user_created", "bug_reports", ["user_id", "created_at"])


def downgrade():
    op.drop_index("ix_bug_reports_user_created", table_name="bug_reports")
    op.drop_table("bug_reports")
