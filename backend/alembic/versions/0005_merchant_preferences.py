"""Add per-user remembered merchant categories (Workstream B).

Revision ID: 0005_merchant_preferences
Revises: 0002_ledger_save

NOTE: this is numbered 0005 because the chatbot workstream owns 0003_chat_usage
and 0004_chat_keyword_search, which are not on main yet. Once they are, change
down_revision below to "0004_chat_keyword_search" BEFORE this migration is run
on any real database, so there is one chain with one head.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_merchant_preferences"
down_revision = "0002_ledger_save"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "merchant_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("merchant_key", sa.String(length=128), nullable=False),
        sa.Column("bucket", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "merchant_key", name="uq_user_merchant_key"),
    )
    op.create_index("ix_merchant_preferences_user_id", "merchant_preferences", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_merchant_preferences_user_id", table_name="merchant_preferences")
    op.drop_table("merchant_preferences")
