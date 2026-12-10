"""Add pending chat category changes and their audit records."""

import sqlalchemy as sa
from alembic import op

revision = "0006_chat_category_edit"
down_revision = "0005_merchant_preferences"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chat_category_actions",
        sa.Column("action_id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ledger_id", sa.String(32), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.Column("receipt_hash", sa.String(64), nullable=False),
        sa.Column("old_bucket", sa.String(64), nullable=False),
        sa.Column("old_category", sa.String(128), nullable=False),
        sa.Column("new_bucket", sa.String(64), nullable=False),
        sa.Column("new_category", sa.String(128), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_chat_category_actions_owner_status", "chat_category_actions", ["user_id", "status"])


def downgrade():
    op.drop_index("ix_chat_category_actions_owner_status", table_name="chat_category_actions")
    op.drop_table("chat_category_actions")
