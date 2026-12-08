"""Workstream B tests: GET /api/categorization/suggestions (read-only, synthetic data)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.tests.ledger_fixtures import seed_user_data

URL = "/api/categorization/suggestions"


@pytest.fixture()
def client_and_session(tmp_path):
    test_engine = create_db_engine(f"sqlite:///{tmp_path / 'test_categorization.db'}")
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


def register(client: TestClient, username: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "Password123!"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def expense(note, bucket="Uncategorized", category="Uncategorized", **extra):
    return {"amount": 100, "bucket": bucket, "category": category, "date": "2026-12-01", "note": note, **extra}


def seed(client, headers, expenses):
    res = seed_user_data(client, "/api/user/data", json={"expenses": expenses}, headers=headers)
    assert res.status_code == 200
    return {row["note"]: row for row in res.json()["expenses"]}


def by_ledger_id(client, headers):
    res = client.get(URL, headers=headers)
    assert res.status_code == 200
    return {s["ledgerId"]: s for s in res.json()["suggestions"]}


def test_requires_sign_in(client_and_session):
    client, _ = client_and_session
    assert client.get(URL).status_code == 401


def test_suggests_only_for_rows_without_a_real_category(client_and_session):
    client, _ = client_and_session
    headers = register(client, "suggest_user")
    rows = seed(
        client,
        headers,
        [
            expense("Swiggy"),
            expense("Alex Store"),
            expense("BigBasket", "Needs", "Other Needs"),
            expense("Flipkart", "Needs", "Other Needs"),
            expense("Netflix", "Wants", "Shopping"),
            expense("Uber", "Wants", "Team outing"),
            expense("Zomato", type="credit"),
            expense("Zerodha", "Savings", "Other Savings", isInvestment=True, assetType="Stocks"),
            expense("BLINKITCOMMERCE", "Needs", "Uncategorized"),
        ],
    )

    found = by_ledger_id(client, headers)

    assert set(found) == {rows["Swiggy"]["ledgerId"], rows["BigBasket"]["ledgerId"], rows["BLINKITCOMMERCE"]["ledgerId"]}
    assert found[rows["Swiggy"]["ledgerId"]] == {
        "ledgerId": rows["Swiggy"]["ledgerId"],
        "bucket": "Wants",
        "category": "Food Delivery",
        "confidence": 0.9,
        "reason": "Known merchant: swiggy",
        "source": "rule",
    }
    # A bucket the user already chose is kept: the category is picked inside it...
    assert (found[rows["BigBasket"]["ledgerId"]]["bucket"], found[rows["BigBasket"]["ledgerId"]]["category"]) == (
        "Needs",
        "Groceries",
    )
    assert found[rows["BLINKITCOMMERCE"]["ledgerId"]]["confidence"] == 0.75
    # ...and a rule pointing at another bucket (Flipkart is Wants) gives no suggestion.
    assert rows["Flipkart"]["ledgerId"] not in found


def test_reading_suggestions_changes_nothing(client_and_session):
    client, _ = client_and_session
    headers = register(client, "readonly_user")
    seed(client, headers, [expense("Swiggy"), expense("BigBasket", "Needs", "Other Needs")])
    before = client.get("/api/user/data", headers=headers).json()["expenses"]

    assert len(by_ledger_id(client, headers)) == 2
    assert len(by_ledger_id(client, headers)) == 2

    after = client.get("/api/user/data", headers=headers).json()["expenses"]
    assert after == before
    assert [row["rowVersion"] for row in after] == [1, 1]


def test_suggestions_are_private_to_each_user(client_and_session):
    client, _ = client_and_session
    first = register(client, "first_user")
    second = register(client, "second_user")
    seed(client, first, [expense("Swiggy")])

    assert len(by_ledger_id(client, first)) == 1
    assert by_ledger_id(client, second) == {}


def test_phone_captured_rows_get_suggestions_and_a_tapped_bucket_is_respected(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "capture_user")

    def capture(capture_id, payee, timestamp, category=None):
        body = {
            "raw_text": f"SBI Transaction Alert Dear UPI user A/C XXXX1234 debited by 450.00 on date 01Dec26 trf to {payee} If not u? call-1800111109",
            "source_type": "notification",
            "sender_or_package": "com.sbi.SBIFreedomPlus",
            "timestamp": timestamp,
            "capture_id": capture_id,
        }
        if category:
            body["category"] = category
        res = client.post("/api/ingest", json=body, headers=headers)
        assert res.status_code == 200 and res.json()["status"] == "stored"

    # Since auto-categorization at capture, a confident match (an exact brand) is applied when the
    # capture is stored, so it needs no suggestion. Suggestions remain for medium-confidence matches.
    capture("cap-1", "BLINKITCOMMERCE", 1796100000000)  # run-together name, popup ignored -> Uncategorized
    capture("cap-2", "Swiggy", 1796100060000, "Need")  # user tapped Need -> Other Needs
    capture("cap-3", "Sunrise Pharmacy", 1796100120000, "Need")  # generic word, tapped Need -> Other Needs
    capture("cap-4", "Alex Store", 1796100180000)
    capture("cap-5", "Swiggy", 1796100240000)  # exact brand -> categorized at capture
    capture("cap-6", "BLINKITCOMMERCE", 1796100300000, "Want")  # tapped Want: a Needs rule must not be offered

    with session_factory() as db:
        ledger_ids = {row.capture_id: row.ledger_id for row in db.query(models.Transaction).all()}

    found = by_ledger_id(client, headers)

    assert set(found) == {ledger_ids["cap-1"], ledger_ids["cap-3"]}
    assert (found[ledger_ids["cap-1"]]["bucket"], found[ledger_ids["cap-1"]]["category"]) == ("Needs", "Groceries")
    assert (found[ledger_ids["cap-3"]]["bucket"], found[ledger_ids["cap-3"]]["category"]) == ("Needs", "Medical")

    with session_factory() as db:
        auto_row = db.query(models.Transaction).filter(models.Transaction.capture_id == "cap-5").one()
        assert (auto_row.bucket, auto_row.category) == ("Wants", "Food Delivery")
