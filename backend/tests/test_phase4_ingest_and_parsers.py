"""Phase 4 tests: bank_parsers.py, shared parser fixtures, /api/ingest two-stage dedupe, concurrency, and savings_warning."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.services.bank_parsers import parse_transaction_message, quick_peek_extract, resolve_bank_label

FIXTURES_PATH = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "bank_parser_fixtures.json"
PARSER_FIXTURES = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))


@pytest.fixture()
def client_and_session(tmp_path):
    """Provide an isolated file-backed SQLite DB and TestClient per test."""
    db_file = tmp_path / "test_phase4.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(target_engine=test_engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc, session_factory
    app.dependency_overrides.clear()
    test_engine.dispose()


def _setup_user(client: TestClient, username: str = "ingest_user", income: float = 50000, phone: str = "9876543210") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "Password123!"},
    )
    assert res.status_code == 201
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    client.post(
        "/api/user/data",
        json={
            "profile": {
                "profession": "Salaried",
                "income": income,
                "budgetSplits": {"needs": 50, "wants": 30, "savings": 20},
                "bankingConnected": True,
                "smsConsent": True,
            },
            "preferences": {
                "notifications": {"overspend": True, "renewal": True, "goals": True, "phoneNumber": phone},
                "darkMode": True,
            },
        },
        headers=headers,
    )
    return headers


def test_shared_bank_parser_and_quickpeek_fixtures():
    """Run anonymized shared fixtures against both bank_parsers.py and quick_peek_extract()."""
    for case in PARSER_FIXTURES["cases"]:
        suites = case["suites"]
        if "quickpeek" in suites:
            qp = quick_peek_extract(case["raw_text"])
            assert qp == case["quickpeek"], f"QuickPeek mismatch on {case['id']}"

        if "parser" in suites:
            exp = case["parser"]
            resolved = resolve_bank_label(case["source_type"], case["sender_or_package"])
            if not exp["matched"]:
                parsed = parse_transaction_message(resolved[0], resolved[1], case["raw_text"]) if resolved else None
                assert parsed is None, f"Expected non-match on {case['id']}"
            else:
                assert resolved is not None, f"Bank label failed to resolve for {case['id']}"
                parsed = parse_transaction_message(resolved[0], resolved[1], case["raw_text"])
                assert parsed is not None, f"Parser returned None on {case['id']}"
                assert parsed.amount == exp["amount"], case["id"]
                assert parsed.type == exp["type"], case["id"]
                assert parsed.reason == exp["reason"], case["id"]
                assert parsed.available_balance == exp["availableBalance"], case["id"]
                assert parsed.bank == exp["bank"], case["id"]
                assert parsed.auto_skip == exp["autoSkip"], case["id"]


def test_ingest_plain_retry_and_late_categorization_and_no_overwrite(client_and_session):
    """Covers: plain retry, retry carrying category, retry after 5s window, and no overwrite of set category."""
    client, session_factory = client_and_session
    headers = _setup_user(client)

    ts = 1796112000000
    payload = {
        "raw_text": "HDFC Bank: Sent Rs.1,850.00 To Demo Cafe On 01-12-26. Avl Bal Rs.32,040.00",
        "source_type": "sms",
        "sender_or_package": "HDFCBK",
        "timestamp": ts,
        "capture_id": "cap-001",
    }

    # 1. Initial capture (no category -> Uncategorized, needs_categorization)
    r1 = client.post("/api/ingest", json=payload, headers=headers)
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["status"] == "stored"
    assert b1["deduplicated_by"] is None
    assert b1["action"] == "needs_categorization"
    assert b1["bucket"] == "Uncategorized"
    assert b1["amount"] == 1850.0
    surviving_id = b1["id"]
    assert surviving_id

    # 2. Plain retry of same capture_id
    r2 = client.post("/api/ingest", json=payload, headers=headers)
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["status"] == "duplicate"
    assert b2["deduplicated_by"] == "capture_id"
    assert b2["id"] == surviving_id
    assert b2["bucket"] == "Uncategorized"

    # 3. Retry carrying user-chosen category (arriving after 5s window has passed)
    r3 = client.post(
        "/api/ingest",
        json={**payload, "category": "Want"},
        headers=headers,
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["status"] == "duplicate"
    assert b3["deduplicated_by"] == "capture_id"
    assert b3["id"] == surviving_id
    assert b3["bucket"] == "Wants"
    assert b3["category"] == "Other Wants"

    # 4. Late retry with a DIFFERENT category must NOT overwrite Wants
    r4 = client.post(
        "/api/ingest",
        json={**payload, "category": "Need"},
        headers=headers,
    )
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["id"] == surviving_id
    assert b4["bucket"] == "Wants"
    assert b4["category"] == "Other Wants"

    with session_factory() as db:
        assert db.query(models.Transaction).count() == 1
        assert db.query(models.CaptureAlias).count() == 1


def test_ingest_5s_absorb_and_absorbed_capture_retry_after_window(client_and_session):
    """Covers: 5s window absorb (client capture timestamp), CaptureAlias persistence, and retry of absorbed capture_id."""
    client, session_factory = client_and_session
    headers = _setup_user(client)

    ts = 1796112000000
    # Capture 1: Bank SMS arrives first
    sms_res = client.post(
        "/api/ingest",
        json={
            "raw_text": "HDFC Bank: Sent Rs.500.00 To Metro Rail On 01-12-26. Avl Bal Rs.20,000.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": ts,
            "capture_id": "cap-sms-1",
        },
        headers=headers,
    ).json()
    assert sms_res["status"] == "stored"
    surviving_id = sms_res["id"]

    # Capture 2: Notification for same spend arrives 2.5s later with a NEW capture_id
    notif_payload = {
        "raw_text": "HDFC Bank: Sent Rs.500.00 To Metro Rail On 01-12-26. Avl Bal Rs.20,000.00",
        "source_type": "notification",
        "sender_or_package": "com.snapwork.hdfc",
        "timestamp": ts + 2500,
        "capture_id": "cap-notif-2",
    }
    notif_res = client.post("/api/ingest", json=notif_payload, headers=headers).json()
    assert notif_res["status"] == "duplicate"
    assert notif_res["deduplicated_by"] == "5s_window"
    assert notif_res["id"] == surviving_id

    # Retry of the ABSORBED capture_id ("cap-notif-2") resolves surviving row via capture_aliases
    # even with late category filling Uncategorized -> Needs
    retry_absorbed = client.post(
        "/api/ingest",
        json={**notif_payload, "category": "Need"},
        headers=headers,
    ).json()
    assert retry_absorbed["status"] == "duplicate"
    assert retry_absorbed["deduplicated_by"] == "capture_id"
    assert retry_absorbed["id"] == surviving_id
    assert retry_absorbed["bucket"] == "Needs"

    # Separate transaction beyond 5000ms (with same amount & type) is NOT absorbed
    later_res = client.post(
        "/api/ingest",
        json={
            "raw_text": "HDFC Bank: Sent Rs.500.00 To Coffee Shop On 01-12-26. Avl Bal Rs.19,500.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": ts + 7000,
            "capture_id": "cap-sms-3",
        },
        headers=headers,
    ).json()
    assert later_res["status"] == "stored"
    assert later_res["deduplicated_by"] is None
    assert later_res["id"] != surviving_id

    with session_factory() as db:
        assert db.query(models.Transaction).count() == 2
        assert db.query(models.CaptureAlias).count() == 3


def test_ingest_simultaneous_requests_and_integrity_error_guard(client_and_session):
    """Covers concurrent requests & UNIQUE(user_id, capture_id) IntegrityError fallback without 500."""
    client, session_factory = client_and_session
    headers = _setup_user(client, username="race_user")

    payload = {
        "raw_text": "You paid ₹299.00 to Demo Bakery on 01 Dec 2026 via UPI",
        "source_type": "notification",
        "sender_or_package": "money.super.payments",
        "timestamp": 1796112050000,
        "capture_id": "cap-race-99",
    }

    # 1. Real concurrent threads calling POST /api/ingest simultaneously
    def _post():
        return client.post("/api/ingest", json=payload, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_post)
        f2 = pool.submit(_post)
        r1 = f1.result()
        r2 = f2.result()

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]

    with session_factory() as db:
        assert db.query(models.Transaction).count() == 1

    # 2. Explicit IntegrityError race simulation (bypassing Stage 1 pre-check to test DB constraint catch)
    from backend.routers.ingest import _resolve_existing_by_capture_id as real_lookup

    calls = {"count": 0}

    def _race_lookup(db, user_id, capture_id):
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return real_lookup(db, user_id, capture_id)

    with session_factory() as db:
        expected_id = db.query(models.Transaction).first().external_id

    with patch("backend.routers.ingest._resolve_existing_by_capture_id", side_effect=_race_lookup):
        raced = client.post("/api/ingest", json={**payload, "category": "Want"}, headers=headers)
        assert raced.status_code == 200
        assert raced.json()["deduplicated_by"] == "capture_id"
        assert raced.json()["id"] == expected_id
        assert raced.json()["bucket"] == "Wants"


def test_ingest_savings_warning_and_ignored_otp(client_and_session):
    """Covers savings_warning payload once per month when remaining < savingsTarget, and ignored OTPs."""
    client, _ = client_and_session
    # Income 50,000, savings 20% -> target 10,000. Debit 42,000 leaves 8,000 < 10,000 -> warning!
    headers = _setup_user(client, username="warn_user", income=50000, phone="9988776655")

    otp_res = client.post(
        "/api/ingest",
        json={
            "raw_text": "Your OTP for HDFC NetBanking is 123456. Do not share.",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": 1796112000000,
            "capture_id": "cap-otp-1",
        },
        headers=headers,
    )
    assert otp_res.status_code == 200
    assert otp_res.json()["status"] == "ignored"
    assert otp_res.json()["id"] is None

    # First large debit triggers savings_warning
    big_spend = client.post(
        "/api/ingest",
        json={
            "raw_text": "HDFC Bank: Sent Rs.42,000.00 To Landlord On 01-12-26. Avl Bal Rs.8,000.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": 1796112100000,
            "capture_id": "cap-rent-1",
            "category": "Need",
        },
        headers=headers,
    ).json()
    assert big_spend["status"] == "stored"
    assert big_spend["savings_warning"] is not None
    assert big_spend["savings_warning"]["triggered"] is True
    assert big_spend["savings_warning"]["phone_number"] == "9988776655"
    assert big_spend["savings_warning"]["remaining_balance"] == 8000
    assert big_spend["savings_warning"]["savings_target"] == 10000

    # Second debit in the same month does NOT repeat savings_warning
    second_spend = client.post(
        "/api/ingest",
        json={
            "raw_text": "HDFC Bank: Sent Rs.500.00 To Cafe On 01-12-26. Avl Bal Rs.7,500.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": 1796112200000,
            "capture_id": "cap-cafe-2",
        },
        headers=headers,
    ).json()
    assert second_spend["status"] == "stored"
    assert second_spend["savings_warning"] is None


def test_ingest_all_five_banks_autoskip_and_traps_end_to_end(client_and_session):
    """Verify /api/ingest handles all 5 bank debits, all 4 autoSkipPatterns, and all trap messages."""
    client, session_factory = client_and_session
    headers = _setup_user(client, username="allbanks_user", income=200000, phone="")

    # 1. One qualifying debit per supported bank (SBI, HDFC, Canara, Union Bank, SuperMoney)
    debit_cases = [
        c for c in PARSER_FIXTURES["cases"]
        if c["parser"]["matched"] and c["parser"]["type"] == "debit" and not c["parser"]["autoSkip"]
    ]
    assert {c["parser"]["bank"] for c in debit_cases} == {"SBI", "HDFC", "Canara", "Union Bank", "SuperMoney"}

    base_ts = 1796200000000
    for idx, case in enumerate(debit_cases):
        res = client.post(
            "/api/ingest",
            json={
                "raw_text": case["raw_text"],
                "source_type": case["source_type"],
                "sender_or_package": case["sender_or_package"],
                "timestamp": base_ts + idx * 10_000,
                "capture_id": f"cap-bank-{idx}",
            },
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "stored"
        assert body["action"] == "needs_categorization"
        assert body["bank"] == case["parser"]["bank"]
        assert body["amount"] == case["parser"]["amount"]

    # 2. All 4 autoSkipPatterns (refund, cashback, interest, reversal) auto-file cleanly without Uncategorized
    autoskip_cases = [c for c in PARSER_FIXTURES["cases"] if c["parser"]["autoSkip"]]
    assert len(autoskip_cases) == 4
    for idx, case in enumerate(autoskip_cases):
        res = client.post(
            "/api/ingest",
            json={
                "raw_text": case["raw_text"],
                "source_type": case["source_type"],
                "sender_or_package": case["sender_or_package"],
                "timestamp": base_ts + 200_000 + idx * 10_000,
                "capture_id": f"cap-skip-{idx}",
            },
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "stored"
        assert body["action"] == "auto_filed"
        assert body["bucket"] == "Savings"
        assert body["category"] == "Other Income"

    # 3. Trap cases (OTP, promo, declined, balance-only) are ignored and create 0 rows
    trap_cases = [c for c in PARSER_FIXTURES["cases"] if not c["parser"]["matched"]]
    assert len(trap_cases) == 4
    for idx, case in enumerate(trap_cases):
        res = client.post(
            "/api/ingest",
            json={
                "raw_text": case["raw_text"],
                "source_type": case["source_type"],
                "sender_or_package": case["sender_or_package"],
                "timestamp": base_ts + 400_000 + idx * 10_000,
                "capture_id": f"cap-trap-{idx}",
            },
            headers=headers,
        )
        assert res.status_code == 200
        assert res.json()["status"] == "ignored"
        assert res.json()["id"] is None

    with session_factory() as db:
        assert db.query(models.Transaction).count() == len(debit_cases) + len(autoskip_cases)
