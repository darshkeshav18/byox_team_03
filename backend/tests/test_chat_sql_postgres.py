"""Optional PostgreSQL source integration using only rollback-scoped temp data."""

import os
from datetime import datetime
from time import monotonic

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateColumn

from backend.models import Transaction
from backend.services.chat.sql_sandbox import execute_sql
from backend.services.chat.usage import IST


def test_postgres_owner_snapshot_into_isolated_query_engine():
    url = os.environ.get("MONEYWISE_SQL_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("POSTGRES SQL SOURCE NOT TESTED: set MONEYWISE_SQL_TEST_POSTGRES_URL to a disposable database")
    database = make_url(url)
    if database.get_backend_name() != "postgresql" or database.database != "moneywise_sql_test":
        pytest.fail("This test requires a disposable PostgreSQL database named moneywise_sql_test")
    engine = create_engine(database.set(drivername="postgresql+psycopg"))
    try:
        with engine.connect() as connection, Session(bind=connection) as session:
            columns = ", ".join(str(CreateColumn(column).compile(dialect=engine.dialect))
                                for column in Transaction.__table__.columns)
            connection.exec_driver_sql(f"CREATE TEMP TABLE transactions ({columns}) ON COMMIT DROP")
            today = datetime.now(IST).date()
            session.add_all([
                Transaction(id=1, user_id=1, external_id="demo-1", amount=400, bucket="Needs",
                            category="Groceries", txn_date=today.isoformat()),
                Transaction(id=2, user_id=2, external_id="demo-2", amount=2_000, bucket="Needs",
                            category="Groceries", txn_date=today.isoformat()),
            ])
            session.flush()
            result = execute_sql(session, 1, "SELECT SUM(amount_inr) FROM my_transactions", today, monotonic() + 3)
            assert "₹400" in result["reply"]
            assert "2,000" not in result["reply"]
    finally:
        engine.dispose()
