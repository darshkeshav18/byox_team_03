"""Phase 2 tests: Argon2 + JWT auth, relational /api/user/data round trip, and 5s dedupe."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.security import create_access_token
from backend.tests.ledger_fixtures import ledger_creates, seed_user_data


@pytest.fixture()
def client_and_db(tmp_path):
    """Provide an isolated SQLite DB and FastAPI TestClient per test."""
    db_file = tmp_path / "test_phase2.db"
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
    with TestClient(app) as client:
        yield client, session_factory
    app.dependency_overrides.clear()
    test_engine.dispose()


def _register_and_token(client: TestClient, username: str = "arjun_dev", password: str = "SuperSecret123!") -> str:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


def test_register_success_and_argon2_hash(client_and_db):
    """Registration creates user with Argon2id hash and returns JWT."""
    client, session_factory = client_and_db
    res = client.post(
        "/api/auth/register",
        json={"username": "Arjun_Dev", "email": "arjun@example.com", "password": "MyPassword99"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["success"] is True
    assert body["username"] == "Arjun_Dev"
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20

    with session_factory() as db:
        user = db.query(models.User).filter_by(username_lower="arjun_dev").one()
        assert user.password_hash.startswith("$argon2")


def test_register_failures_and_duplicate_user(client_and_db):
    """Missing fields, short password, and duplicate usernames return 400 with {'error': ...}."""
    client, _ = client_and_db

    missing = client.post("/api/auth/register", json={"username": "", "password": ""})
    assert missing.status_code == 400
    assert missing.json() == {"error": "Username and password are required"}

    short_pw = client.post("/api/auth/register", json={"username": "validuser", "password": "123"})
    assert short_pw.status_code == 400
    assert "8 characters" in short_pw.json()["error"]

    first = client.post("/api/auth/register", json={"username": "DarshTest", "password": "Password123"})
    assert first.status_code == 201

    dup = client.post("/api/auth/register", json={"username": "darshtest", "password": "Password123"})
    assert dup.status_code == 400
    assert dup.json() == {"error": "Username already registered"}


def test_login_success_and_failures(client_and_db):
    """Login returns JWT on valid credentials and 400/401 on invalid attempts."""
    client, _ = client_and_db
    _register_and_token(client, "maya_k", "StrongPass!9")

    missing = client.post("/api/auth/login", json={"username": "", "password": "StrongPass!9"})
    assert missing.status_code == 400
    assert missing.json() == {"error": "Username and password are required"}

    wrong_pw = client.post("/api/auth/login", json={"username": "maya_k", "password": "WrongPassword"})
    assert wrong_pw.status_code == 401
    assert wrong_pw.json() == {"error": "Invalid username or password"}

    unknown = client.post("/api/auth/login", json={"username": "nobody", "password": "StrongPass!9"})
    assert unknown.status_code == 401
    assert unknown.json() == {"error": "Invalid username or password"}

    ok = client.post("/api/auth/login", json={"username": "MAYA_K", "password": "StrongPass!9"})
    assert ok.status_code == 200
    data = ok.json()
    assert data["success"] is True
    assert data["username"] == "maya_k"
    assert data["token_type"] == "bearer"
    assert data["access_token"]


def test_bad_and_expired_tokens_rejected(client_and_db):
    """Protected routes reject missing, malformed, unknown-user, and expired JWTs with 401."""
    client, _ = client_and_db
    _register_and_token(client, "token_user", "Password123!")

    no_hdr = client.get("/api/user/data")
    assert no_hdr.status_code == 401
    assert no_hdr.json() == {"error": "Unauthorized access"}

    bad_scheme = client.get("/api/user/data", headers={"Authorization": "Basic abc123"})
    assert bad_scheme.status_code == 401

    tampered = client.get("/api/user/data", headers={"Authorization": "Bearer not.a.valid.jwt"})
    assert tampered.status_code == 401
    assert tampered.json() == {"error": "Invalid token"}

    # Plain username Bearer header from legacy API must now fail
    legacy_username_hdr = client.get("/api/user/data", headers={"Authorization": "Bearer token_user"})
    assert legacy_username_hdr.status_code == 401

    expired_token = create_access_token(
        subject="token_user",
        public_id="u123",
        expires_delta=timedelta(seconds=-10),
    )
    expired = client.get("/api/user/data", headers={"Authorization": f"Bearer {expired_token}"})
    assert expired.status_code == 401
    assert expired.json() == {"error": "Token expired"}


def test_user_data_round_trip_and_investments_reassembly(client_and_db):
    """POST /api/user/data splits into relational tables and GET reassembles exact shape + investments."""
    client, session_factory = client_and_db
    token = _register_and_token(client, "wealth_user", "WealthPass123!")
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "profile": {
            "profession": "Salaried",
            "income": 120000,
            "budgetSplits": {"needs": 50, "wants": 30, "savings": 20},
            "bankingConnected": True,
            "smsConsent": True,
        },
        "expenses": [
            {
                "id": "exp1",
                "amount": 25000,
                "bucket": "Needs",
                "category": "Rent",
                "date": "2026-12-01",
                "note": "Apartment Rent",
                "type": "debit",
                "isRecurring": True,
                "isInvestment": False,
                "assetType": "",
            },
            {
                "id": "inv1",
                "amount": 10000,
                "bucket": "Savings",
                "category": "Mutual Funds",
                "date": "2026-12-01",
                "note": "Nifty 50 Index SIP",
                "type": "debit",
                "isRecurring": True,
                "isInvestment": True,
                "assetType": "Mutual Funds",
            },
            {
                "id": "inv2",
                "amount": 5000,
                "bucket": "Savings",
                "category": "Mutual Funds",
                "date": "2026-12-05",
                "note": "Nifty 50 Index SIP",
                "type": "debit",
                "isRecurring": True,
                "isInvestment": True,
                "assetType": "Mutual Funds",
            },
        ],
        "subscriptions": [
            {
                "id": "sub1",
                "name": "Netflix",
                "cost": 649,
                "billingDate": 29,
                "lastUsedDate": "2026-11-28",
            }
        ],
        "goals": [
            {
                "id": "goal1",
                "name": "Emergency Fund",
                "target": 300000,
                "linkedSplitPercent": 60,
                "createdAt": "2026-11-01",
            }
        ],
        "preferences": {
            "notifications": {"overspend": True, "renewal": True, "goals": True, "phoneNumber": "9876543210"},
            "darkMode": False,
            "showTooltips": False,
            "tourCompleted": True,
            "hideBalance": True,
            "warnedThresholds": {"2026-12": {"Needs": {"30": True, "50": True}}},
        },
    }

    post_res = seed_user_data(client, "/api/user/data", json=payload, headers=headers)
    assert post_res.status_code == 200
    assert post_res.json()["success"] is True
    assert post_res.json()["message"] == "Finance data synced successfully"

    get_res = client.get("/api/user/data", headers=headers)
    assert get_res.status_code == 200
    fetched = get_res.json()

    assert fetched["profile"] == payload["profile"]
    assert len(fetched["expenses"]) == 3
    assert fetched["subscriptions"] == payload["subscriptions"]
    assert fetched["goals"] == payload["goals"]
    assert fetched["preferences"]["darkMode"] is False
    assert fetched["preferences"]["hideBalance"] is True
    assert fetched["preferences"]["warnedThresholds"] == {"2026-12": {"Needs": {"30": True, "50": True}}}

    # Reassembled investments array aggregates matching holdings cleanly
    assert fetched["investments"] == [
        {
            "name": "Nifty 50 Index SIP",
            "type": "Mutual Funds",
            "amount": 15000.0,
            "lastDate": "2026-12-05",
        }
    ]

    # Replaying the original create keys must not duplicate investment rows.
    roundtrip = client.post("/api/user/data", json={"ledgerChanges": ledger_creates(payload["expenses"])}, headers=headers)
    assert roundtrip.status_code == 200
    fetched_again = client.get("/api/user/data", headers=headers).json()
    assert len(fetched_again["expenses"]) == 3
    assert len(fetched_again["investments"]) == 1

    # Verify relational storage directly
    with session_factory() as db:
        assert db.query(models.Transaction).count() == 3
        assert db.query(models.Subscription).count() == 1
        assert db.query(models.SavingsGoal).count() == 1
        assert db.query(models.BudgetThresholdWarning).count() == 2


def test_transaction_add_and_5s_dedupe(client_and_db):
    """POST /api/transaction/add updates matching txn within 5000ms and inserts beyond 5000ms."""
    client, _ = client_and_db
    token = _register_and_token(client, "sync_user", "SyncPass123!")
    headers = {"Authorization": f"Bearer {token}"}

    bad = client.post("/api/transaction/add", json={"type": "debit"}, headers=headers)
    assert bad.status_code == 400
    assert bad.json() == {"error": "Amount and type are required"}

    base_ts = 1796112000000
    first = client.post(
        "/api/transaction/add",
        json={
            "amount": 450,
            "type": "debit",
            "category": "Uncategorized",
            "reason": "Swiggy",
            "bank": "HDFC",
            "timestamp": base_ts,
        },
        headers=headers,
    )
    assert first.status_code == 200
    assert first.json()["message"] == "Transaction added successfully"
    assert first.json()["expense"]["bucket"] == "Uncategorized"

    # Within 5000ms -> updates existing transaction
    updated = client.post(
        "/api/transaction/add",
        json={
            "amount": 450,
            "type": "debit",
            "category": "Want",
            "reason": "Swiggy Lunch",
            "bank": "HDFC",
            "timestamp": base_ts + 3000,
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["message"] == "Transaction updated successfully"
    assert updated.json()["expense"]["bucket"] == "Wants"
    assert updated.json()["expense"]["category"] == "Other Wants"
    assert updated.json()["expense"]["note"] == "Swiggy Lunch"

    # Beyond 5000ms -> creates a separate transaction
    second = client.post(
        "/api/transaction/add",
        json={
            "amount": 450,
            "type": "debit",
            "category": "Need",
            "reason": "Metro Recharge",
            "bank": "HDFC",
            "timestamp": base_ts + 6000,
        },
        headers=headers,
    )
    assert second.status_code == 200
    assert second.json()["message"] == "Transaction added successfully"

    # Credit transaction maps to Savings / Other Income
    credit = client.post(
        "/api/transaction/add",
        json={
            "amount": 3000,
            "type": "credit",
            "reason": "Cashback",
            "bank": "SBI",
            "timestamp": base_ts + 10000,
        },
        headers=headers,
    )
    assert credit.status_code == 200
    assert credit.json()["expense"]["bucket"] == "Savings"
    assert credit.json()["expense"]["category"] == "Other Income"
    assert credit.json()["expense"]["type"] == "credit"

    all_data = client.get("/api/user/data", headers=headers).json()
    assert len(all_data["expenses"]) == 3


def test_user_isolation_from_jwt(client_and_db):
    """User A's JWT cannot read or overwrite User B's data."""
    client, _ = client_and_db
    token_a = _register_and_token(client, "user_alpha", "AlphaPass123!")
    token_b = _register_and_token(client, "user_beta", "BetaPass123!")

    client.post(
        "/api/user/data",
        json={
            "profile": {
                "profession": "Student",
                "income": 15000,
                "budgetSplits": {"needs": 50, "wants": 30, "savings": 20},
            }
        },
        headers={"Authorization": f"Bearer {token_a}"},
    )

    data_b = client.get("/api/user/data", headers={"Authorization": f"Bearer {token_b}"}).json()
    assert data_b["profile"] is None
    assert data_b["expenses"] == []
