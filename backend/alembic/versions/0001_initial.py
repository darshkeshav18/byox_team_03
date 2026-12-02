"""Baseline MoneyWise relational schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-02 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("username_lower", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_admin", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_index("ix_users_public_id", "users", ["public_id"], unique=True)
    op.create_index("ix_users_username_lower", "users", ["username_lower"], unique=True)

    op.create_table(
        "user_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("profession", sa.String(length=64), nullable=False),
        sa.Column("income", sa.Float(), nullable=False),
        sa.Column("needs_split", sa.Integer(), nullable=False),
        sa.Column("wants_split", sa.Integer(), nullable=False),
        sa.Column("savings_split", sa.Integer(), nullable=False),
        sa.Column("banking_connected", sa.Boolean(), nullable=False),
        sa.Column("sms_consent", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("notify_overspend", sa.Boolean(), nullable=False),
        sa.Column("notify_renewal", sa.Boolean(), nullable=False),
        sa.Column("notify_goals", sa.Boolean(), nullable=False),
        sa.Column("phone_number", sa.String(length=32), nullable=False),
        sa.Column("dark_mode", sa.Boolean(), nullable=False),
        sa.Column("show_tooltips", sa.Boolean(), nullable=False),
        sa.Column("tour_completed", sa.Boolean(), nullable=False),
        sa.Column("hide_balance", sa.Boolean(), nullable=False),
        sa.Column("last_warned_month", sa.String(length=7), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "budget_threshold_warnings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("month_key", sa.String(length=7), nullable=False),
        sa.Column("bucket", sa.String(length=16), nullable=False),
        sa.Column("threshold_pct", sa.Integer(), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "month_key", "bucket", "threshold_pct", name="uq_user_month_bucket_pct"),
    )
    op.create_index("ix_budget_threshold_warnings_month_key", "budget_threshold_warnings", ["month_key"], unique=False)
    op.create_index("ix_budget_threshold_warnings_user_id", "budget_threshold_warnings", ["user_id"], unique=False)

    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("external_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("txn_type", sa.String(length=16), nullable=False),
        sa.Column("bucket", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("txn_date", sa.String(length=10), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("is_recurring", sa.Boolean(), nullable=False),
        sa.Column("is_investment", sa.Boolean(), nullable=False),
        sa.Column("asset_type", sa.String(length=64), nullable=False),
        sa.Column("bank", sa.String(length=64), nullable=True),
        sa.Column("available_balance", sa.Float(), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("capture_id", sa.String(length=64), nullable=True),
        sa.Column("dedupe_key", sa.String(length=128), nullable=True),
        sa.Column("timestamp_ms", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "capture_id", name="uq_user_capture_id"),
    )
    op.create_index("ix_transactions_capture_id", "transactions", ["capture_id"], unique=False)
    op.create_index("ix_transactions_dedupe_key", "transactions", ["dedupe_key"], unique=False)
    op.create_index("ix_transactions_external_id", "transactions", ["external_id"], unique=False)
    op.create_index("ix_transactions_txn_date", "transactions", ["txn_date"], unique=False)
    op.create_index("ix_transactions_user_id", "transactions", ["user_id"], unique=False)

    op.create_table(
        "capture_aliases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("capture_id", sa.String(length=64), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "capture_id", name="uq_capture_alias_user_capture"),
    )
    op.create_index("ix_capture_aliases_capture_id", "capture_aliases", ["capture_id"], unique=False)
    op.create_index("ix_capture_aliases_transaction_id", "capture_aliases", ["transaction_id"], unique=False)
    op.create_index("ix_capture_aliases_user_id", "capture_aliases", ["user_id"], unique=False)

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("external_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("cost", sa.Float(), nullable=False),
        sa.Column("billing_date", sa.Integer(), nullable=False),
        sa.Column("last_used_date", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_subscriptions_external_id", "subscriptions", ["external_id"], unique=False)
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"], unique=False)

    op.create_table(
        "savings_goals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("external_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("target", sa.Float(), nullable=False),
        sa.Column("linked_split_percent", sa.Integer(), nullable=False),
        sa.Column("created_date", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_savings_goals_external_id", "savings_goals", ["external_id"], unique=False)
    op.create_index("ix_savings_goals_user_id", "savings_goals", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_savings_goals_user_id", table_name="savings_goals")
    op.drop_index("ix_savings_goals_external_id", table_name="savings_goals")
    op.drop_table("savings_goals")

    op.drop_index("ix_subscriptions_user_id", table_name="subscriptions")
    op.drop_index("ix_subscriptions_external_id", table_name="subscriptions")
    op.drop_table("subscriptions")

    op.drop_index("ix_capture_aliases_user_id", table_name="capture_aliases")
    op.drop_index("ix_capture_aliases_transaction_id", table_name="capture_aliases")
    op.drop_index("ix_capture_aliases_capture_id", table_name="capture_aliases")
    op.drop_table("capture_aliases")

    op.drop_index("ix_transactions_user_id", table_name="transactions")
    op.drop_index("ix_transactions_txn_date", table_name="transactions")
    op.drop_index("ix_transactions_external_id", table_name="transactions")
    op.drop_index("ix_transactions_dedupe_key", table_name="transactions")
    op.drop_index("ix_transactions_capture_id", table_name="transactions")
    op.drop_table("transactions")

    op.drop_index("ix_budget_threshold_warnings_user_id", table_name="budget_threshold_warnings")
    op.drop_index("ix_budget_threshold_warnings_month_key", table_name="budget_threshold_warnings")
    op.drop_table("budget_threshold_warnings")

    op.drop_table("user_preferences")
    op.drop_table("user_profiles")

    op.drop_index("ix_users_username_lower", table_name="users")
    op.drop_index("ix_users_public_id", table_name="users")
    op.drop_table("users")
