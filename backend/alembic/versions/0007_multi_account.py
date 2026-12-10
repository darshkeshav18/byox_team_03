"""Add multi-account support, transaction kinds, transfer pairs, and Primary account backfill."""

from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0007_multi_account"
down_revision = "0006_chat_category_edit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("external_id", sa.String(32), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bank", sa.String(64), nullable=False),
        sa.Column("account_type", sa.String(24), server_default="savings", nullable=False),
        sa.Column("masked_last4", sa.String(4), nullable=True),
        sa.Column("nickname", sa.String(64), nullable=False),
        sa.Column("balance", sa.Float(), nullable=True),
        sa.Column("balance_as_of", sa.String(32), nullable=True),
        sa.Column("credit_limit", sa.Float(), nullable=True),
        sa.Column("include_in_budget", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("include_in_balance", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("needs_setup", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "external_id", name="uq_account_user_ext_id"),
    )
    op.create_index("ix_accounts_external_id", "accounts", ["external_id"])
    op.create_index("ix_accounts_user_id", "accounts", ["user_id"])
    op.create_index("ix_accounts_user_bank_last4", "accounts", ["user_id", "bank", "masked_last4"])

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("account_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_transactions_account_id",
            "accounts",
            ["account_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.add_column(sa.Column("kind", sa.String(16), server_default="expense", nullable=False))
        batch_op.add_column(sa.Column("transfer_pair_id", sa.String(32), nullable=True))
        batch_op.add_column(sa.Column("suggested_transfer_pair_id", sa.String(32), nullable=True))
        batch_op.create_index("ix_transactions_account_id", ["account_id"])
        batch_op.create_index("ix_transactions_transfer_pair_id", ["transfer_pair_id"])

    # Safe backfill for existing users & transactions (preserve totals & income credits)
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE transactions SET kind = 'income' WHERE txn_type = 'credit'"))

    users_rows = bind.execute(sa.text("SELECT id FROM users")).fetchall()
    now = datetime.now(timezone.utc)
    accounts_tbl = sa.table(
        "accounts",
        sa.column("id", sa.Integer),
        sa.column("external_id", sa.String),
        sa.column("user_id", sa.Integer),
        sa.column("bank", sa.String),
        sa.column("account_type", sa.String),
        sa.column("masked_last4", sa.String),
        sa.column("nickname", sa.String),
        sa.column("balance", sa.Float),
        sa.column("balance_as_of", sa.String),
        sa.column("credit_limit", sa.Float),
        sa.column("include_in_budget", sa.Boolean),
        sa.column("include_in_balance", sa.Boolean),
        sa.column("needs_setup", sa.Boolean),
        sa.column("active", sa.Boolean),
        sa.column("created_at", sa.DateTime),
        sa.column("updated_at", sa.DateTime),
    )
    for (uid,) in users_rows:
        ext_id = f"primary-{uuid4().hex[:8]}"
        res = bind.execute(
            sa.insert(accounts_tbl).values(
                external_id=ext_id,
                user_id=uid,
                bank="Primary",
                account_type="savings",
                masked_last4=None,
                nickname="Primary",
                balance=None,
                balance_as_of=None,
                credit_limit=None,
                include_in_budget=True,
                include_in_balance=True,
                needs_setup=False,
                active=True,
                created_at=now,
                updated_at=now,
            )
        )
        acct_pk = res.inserted_primary_key[0] if res.inserted_primary_key else None
        if acct_pk is None:
            acct_pk = bind.execute(
                sa.text("SELECT id FROM accounts WHERE user_id = :uid AND external_id = :ext"),
                {"uid": uid, "ext": ext_id},
            ).scalar_one()
        bind.execute(
            sa.text("UPDATE transactions SET account_id = :aid WHERE user_id = :uid AND account_id IS NULL"),
            {"aid": acct_pk, "uid": uid},
        )


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_index("ix_transactions_transfer_pair_id")
        batch_op.drop_index("ix_transactions_account_id")
        batch_op.drop_constraint("fk_transactions_account_id", type_="foreignkey")
        batch_op.drop_column("suggested_transfer_pair_id")
        batch_op.drop_column("transfer_pair_id")
        batch_op.drop_column("kind")
        batch_op.drop_column("account_id")

    op.drop_index("ix_accounts_user_bank_last4", table_name="accounts")
    op.drop_index("ix_accounts_user_id", table_name="accounts")
    op.drop_index("ix_accounts_external_id", table_name="accounts")
    op.drop_table("accounts")
