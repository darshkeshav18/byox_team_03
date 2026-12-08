"""Add consent-scoped keyword search documents and resumable progress."""

import sqlalchemy as sa
from alembic import op

revision = "0004_chat_keyword_search"
down_revision = "0003_chat_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_search_progress",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("chat_consents.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("last_transaction_id", sa.Integer(), nullable=False),
    )
    op.create_table(
        "chat_search_documents",
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("chat_consents.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("ledger_id", sa.String(32), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("merchant", sa.String(80)),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("keywords", sa.Text(), nullable=False),
        sa.UniqueConstraint("user_id", "ledger_id", name="uq_chat_search_owner_ledger"),
    )
    op.create_index("ix_chat_search_owner_merchant", "chat_search_documents", ["user_id", "merchant"])
    if op.get_context().dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_chat_search_keywords ON chat_search_documents "
            "USING gin (to_tsvector('simple', keywords))"
        )


def downgrade() -> None:
    op.drop_table("chat_search_documents")
    op.drop_table("chat_search_progress")
