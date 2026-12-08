"""Track chat request reservations and usage."""

import sqlalchemy as sa
from alembic import op

revision = "0003_chat_usage"
down_revision = "0002_ledger_save"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_consents",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("receipt", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "chat_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("cost_microusd", sa.Integer(), nullable=False),
        sa.Column("tools_used", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
    )
    op.create_index("ix_chat_usage_user_id", "chat_usage", ["user_id"])
    op.create_index("ix_chat_usage_created_at", "chat_usage", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_chat_usage_created_at", table_name="chat_usage")
    op.drop_index("ix_chat_usage_user_id", table_name="chat_usage")
    op.drop_table("chat_usage")
    op.drop_table("chat_consents")
