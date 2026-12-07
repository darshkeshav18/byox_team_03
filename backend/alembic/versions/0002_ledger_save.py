"""Add stable ledger IDs, optimistic versions and idempotent create keys."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0002_ledger_save"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _save_sqlite_aliases(connection):
    if connection.dialect.name == "sqlite":
        # SQLite batch ALTER rebuilds transactions and can cascade to capture_aliases.
        connection.exec_driver_sql(
            "CREATE TEMP TABLE ledger_alias_backup AS SELECT * FROM capture_aliases"
        )


def _restore_sqlite_aliases(connection):
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql(
            "INSERT INTO capture_aliases "
            "(id, user_id, capture_id, transaction_id, created_at) "
            "SELECT id, user_id, capture_id, transaction_id, created_at "
            "FROM ledger_alias_backup AS saved "
            "WHERE NOT EXISTS (SELECT 1 FROM capture_aliases AS live WHERE live.id = saved.id)"
        )
        connection.exec_driver_sql("DROP TABLE ledger_alias_backup")


def upgrade():
    connection = op.get_bind()
    op.add_column("transactions", sa.Column("ledger_id", sa.String(32)))
    op.add_column("transactions", sa.Column("create_key", sa.String(64)))
    op.add_column(
        "transactions", sa.Column("row_version", sa.Integer(), server_default="1", nullable=False)
    )
    last_id = None
    while True:
        params = {} if last_id is None else {"last_id": last_id}
        after = "" if last_id is None else "WHERE id > :last_id "
        ids = connection.execute(
            sa.text(f"SELECT id FROM transactions {after}ORDER BY id LIMIT 1000"), params,
        ).scalars().all()
        if not ids:
            break
        connection.execute(
            sa.text("UPDATE transactions SET ledger_id = :ledger_id WHERE id = :id"),
            [{"id": txn_id, "ledger_id": uuid4().hex} for txn_id in ids],
        )
        last_id = ids[-1]

    _save_sqlite_aliases(connection)
    with op.batch_alter_table("transactions") as batch:
        batch.alter_column("ledger_id", existing_type=sa.String(32), nullable=False)
        batch.create_unique_constraint("uq_user_ledger_id", ["user_id", "ledger_id"])
        batch.create_unique_constraint("uq_user_ledger_create_key", ["user_id", "create_key"])
    _restore_sqlite_aliases(connection)


def downgrade():
    connection = op.get_bind()
    _save_sqlite_aliases(connection)
    with op.batch_alter_table("transactions") as batch:
        batch.drop_constraint("uq_user_ledger_create_key", type_="unique")
        batch.drop_constraint("uq_user_ledger_id", type_="unique")
        batch.drop_column("row_version")
        batch.drop_column("create_key")
        batch.drop_column("ledger_id")
    _restore_sqlite_aliases(connection)
