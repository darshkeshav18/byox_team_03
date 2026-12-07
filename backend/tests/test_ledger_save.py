"""Ledger concurrency protocol and upgrade/downgrade safety."""

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
import pytest

from backend.database import create_db_engine
from backend.models import CaptureAlias, Transaction, User
from backend.tests.test_phase2_auth_sync import _register_and_token, client_and_db


def _expense(amount):
    return {
        "amount": amount, "bucket": "Wants", "category": "Dining Out",
        "date": "2026-12-07", "note": "Synthetic Cafe",
    }


def _ref(row):
    return {name: row[name] for name in ("ledgerId", "rowVersion")}


def test_save_preserves_new_capture_and_metadata(client_and_db):
    client, sessions = client_and_db
    headers = {"Authorization": f"Bearer {_register_and_token(client, 'ledger_version')}"}

    def save(**changes):
        return client.post("/api/user/data", headers=headers, json={"ledgerChanges": changes})

    created = save(creates=[{"key": "manual-first", "expense": _expense(250)}])
    assert created.status_code == 200
    manual = created.json()["expenses"][0]
    assert manual["rowVersion"] == 1
    assert len(manual["ledgerId"]) == 32
    assert save(creates=[{"key": "manual-first", "expense": _expense(250)}]).json()["expenses"] == [manual]
    assert save(creates=[{"key": "manual-first", "expense": _expense(251)}]).status_code == 409

    with sessions() as db:
        user_id = db.query(User.id).scalar()
        capture = Transaction(
            external_id="duplicate-legacy-id", user_id=user_id, amount=180,
            txn_date="2026-12-07", bank="SBI", available_balance=900,
            raw_text="Synthetic capture", capture_id="capture-one", timestamp_ms=1796601600000,
            source_type="sms", dedupe_key="synthetic-dedupe", bucket="Needs", category="Groceries",
        )
        db.add(capture)
        db.flush()
        db.add(CaptureAlias(user_id=user_id, transaction_id=capture.id, capture_id="capture-alias"))
        db.commit()
        internal_id = capture.id

    edited = save(edits=[{**_ref(manual), "expense": _expense(300)}])
    assert edited.status_code == 200
    updated, captured = edited.json()["expenses"]
    assert updated["amount"] == 300
    assert updated["ledgerId"] == manual["ledgerId"]
    assert updated["rowVersion"] == 2

    old_page = client.post("/api/user/data", headers=headers, json={"expenses": [manual]})
    assert old_page.status_code == 409
    assert "please refresh" in old_page.json()["error"].lower()
    assert save(edits=[{**_ref(manual), "expense": _expense(500)}]).status_code == 409
    assert save(deletes=[_ref(manual)]).status_code == 409

    result = save(edits=[{
        **_ref(captured), "expense": {**captured, "category": "Other Needs", "bank": "fake", "timestamp": 42},
    }])
    assert result.status_code == 200
    with sessions() as db:
        row = db.get(Transaction, internal_id)
        assert row.category == "Other Needs"
        assert row.row_version == 2
        assert (row.capture_id, row.bank, row.raw_text, row.timestamp_ms) == (
            "capture-one", "SBI", "Synthetic capture", 1796601600000,
        )
        assert (row.source_type, row.available_balance, row.dedupe_key) == ("sms", 900, "synthetic-dedupe")
        assert row.capture_aliases[0].capture_id == "capture-alias"
    assert save(deletes=[_ref(updated)]).status_code == 200
    rows = client.get("/api/user/data", headers=headers).json()["expenses"]
    assert [row["ledgerId"] for row in rows] == [captured["ledgerId"]]

    other = {"Authorization": f"Bearer {_register_and_token(client, 'ledger_other')}"}
    denied = client.post("/api/user/data", headers=other, json={
        "ledgerChanges": {"deletes": [_ref(rows[0])]},
    })
    assert denied.status_code == 409
    assert client.get("/api/user/data", headers=headers).json()["expenses"] == rows


def test_migrate_and_downgrade_synthetic_legacy_ledger(tmp_path):
    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "0001_initial")
    engine = create_db_engine(url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (id, public_id, username, username_lower, email, password_hash, is_admin, created_at) "
            "VALUES (:id, :label, :label, :label, '', 'synthetic-only', FALSE, '2026-01-01')"
        ), [{"id": i, "label": f"synthetic_{i}"} for i in (1, 2)])
        conn.execute(text(
            "INSERT INTO transactions (id, external_id, user_id, amount, txn_type, bucket, "
            "category, txn_date, note, is_recurring, is_investment, asset_type, raw_text, bank, "
            "capture_id, timestamp_ms, created_at) "
            "VALUES (:id, :external, :owner, :amount, :kind, :bucket, :category, :date, 'Fixture', "
            "FALSE, FALSE, '', :raw, :bank, :capture, :timestamp, '2026-01-01')"
        ), [{
            "id": i, "external": f"legacy-{i % 18}", "owner": 1 + (i % 2),
            "amount": 23.5 * i, "kind": "credit" if i % 10 == 0 else "debit",
            "bucket": "Savings" if i % 10 == 0 else "Needs",
            "category": "Other Income" if i % 10 == 0 else "Groceries",
            "date": f"2026-{1 + i % 12:02}-07", "raw": "Synthetic bank alert" if i % 3 else None,
            "bank": "SBI" if i % 3 else None, "capture": f"capture-{i}" if i % 3 else None,
            "timestamp": 1796601600000 + i if i % 3 else None,
        } for i in range(1, 1202)])
        conn.execute(text(
            "INSERT INTO capture_aliases (id, user_id, capture_id, transaction_id, created_at) "
            "VALUES (1, 2, 'alias-1', 1, '2026-01-01')"
        ))

    original_columns = "id, external_id, user_id, amount, raw_text, bank, capture_id, timestamp_ms"
    with engine.connect() as conn:
        original = conn.execute(text(f"SELECT {original_columns} FROM transactions ORDER BY id")).all()
    command.upgrade(config, "0002_ledger_save")
    with engine.connect() as conn:
        assert conn.execute(text(f"SELECT {original_columns} FROM transactions ORDER BY id")).all() == original
        ids = conn.execute(text("SELECT ledger_id, row_version FROM transactions")).all()
        assert len({row.ledger_id for row in ids}) == len(ids) == 1201
        assert all(len(row.ledger_id) == 32 and row.row_version == 1 for row in ids)
        assert conn.execute(text("SELECT transaction_id FROM capture_aliases")).scalar_one() == 1
        with pytest.raises(IntegrityError):
            conn.execute(text("UPDATE transactions SET ledger_id = :id WHERE id IN (1, 3)"), {"id": "x" * 32})

    command.downgrade(config, "0001_initial")
    with engine.connect() as conn:
        assert "ledger_id" not in {column["name"] for column in inspect(conn).get_columns("transactions")}
        assert conn.execute(text(f"SELECT {original_columns} FROM transactions ORDER BY id")).all() == original
        assert conn.execute(text("SELECT transaction_id FROM capture_aliases")).scalar_one() == 1
    engine.dispose()


def test_row_version_is_checked_at_database_write_time(client_and_db):
    client, sessions = client_and_db
    headers = {"Authorization": f"Bearer {_register_and_token(client, 'concurrent_editor')}"}
    created = client.post("/api/user/data", headers=headers, json={
        "ledgerChanges": {"creates": [{"key": "concurrent-test", "expense": _expense(100)}]},
    })
    assert created.status_code == 200

    with sessions() as earlier, sessions() as later:
        stale_row = earlier.query(Transaction).one()
        changed_row = later.query(Transaction).one()
        changed_row.category = "Shopping"
        later.commit()
        stale_row.note = "Stale browser edit"
        with pytest.raises(StaleDataError):
            earlier.commit()
        earlier.rollback()

    live = client.get("/api/user/data", headers=headers).json()["expenses"][0]
    assert live["rowVersion"] == 2
    assert live["category"] == "Shopping" and live["note"] == "Synthetic Cafe"
