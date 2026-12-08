"""Workstream B tests: automatic categorization when a capture is stored (synthetic data only)."""

import logging
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.services.categorizer import AUTO_APPLY_MIN_CONFIDENCE, confident_category

BASE_TS = 1796100000000


@pytest.fixture()
def client_and_session(tmp_path):
    test_engine = create_db_engine(f"sqlite:///{tmp_path / 'test_auto_category.db'}")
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


def capture_body(capture_id, payee, minute, category=None):
    """An invented bank notification. Each capture is a minute apart so the 5-second rule never merges them."""
    body = {
        "raw_text": (
            "SBI Transaction Alert Dear UPI user A/C XXXX1234 debited by 450.00 on date 01Dec26 "
            f"trf to {payee} If not u? call-1800111109"
        ),
        "source_type": "notification",
        "sender_or_package": "com.sbi.SBIFreedomPlus",
        "timestamp": BASE_TS + minute * 60_000,
        "capture_id": capture_id,
    }
    if category:
        body["category"] = category
    return body


def capture(client, headers, capture_id, payee, minute, category=None):
    res = client.post("/api/ingest", json=capture_body(capture_id, payee, minute, category), headers=headers)
    assert res.status_code == 200
    return res.json()


def ledger(client, headers):
    res = client.get("/api/user/data", headers=headers)
    assert res.status_code == 200
    return res.json()["expenses"]


def row_for(session_factory, capture_id):
    with session_factory() as db:
        row = db.query(models.Transaction).filter(models.Transaction.capture_id == capture_id).one()
        return row.ledger_id, row.row_version, row.bucket, row.category


def test_threshold_applies_exact_brands_only():
    assert AUTO_APPLY_MIN_CONFIDENCE == 0.85
    assert confident_category("Swiggy Instamart").category == "Groceries"
    assert confident_category("Swiggy").category == "Food Delivery"
    assert confident_category("BLINKITCOMMERCE") is None  # run-together name: suggestion only
    assert confident_category("Sunrise Pharmacy") is None  # generic word: suggestion only
    assert confident_category("Alex Store") is None
    assert confident_category("Flipkart", user_bucket="Needs") is None
    assert confident_category(None) is None


def test_known_merchant_is_categorized_when_the_capture_is_stored(client_and_session):
    client, _ = client_and_session
    headers = register(client, "auto_known")

    body = capture(client, headers, "cap-1", "Swiggy Instamart", 0)

    assert body["status"] == "stored"
    assert body["action"] == "auto_filed"
    assert (body["bucket"], body["category"]) == ("Needs", "Groceries")

    rows = ledger(client, headers)
    assert len(rows) == 1
    assert (rows[0]["bucket"], rows[0]["category"]) == ("Needs", "Groceries")
    assert rows[0]["rowVersion"] == 1
    assert "raw_text" not in rows[0] and "rawText" not in rows[0]


def test_unknown_and_medium_confidence_merchants_are_still_saved_as_uncategorized(client_and_session):
    client, _ = client_and_session
    headers = register(client, "auto_unknown")

    for index, payee in enumerate(["Alex Store", "BLINKITCOMMERCE", "Sunrise Pharmacy"]):
        body = capture(client, headers, f"cap-{index}", payee, index)
        assert body["status"] == "stored"
        assert body["action"] == "needs_categorization"
        assert (body["bucket"], body["category"]) == ("Uncategorized", "Uncategorized")

    assert len(ledger(client, headers)) == 3


def test_bucket_tapped_with_the_first_upload_is_kept(client_and_session):
    client, _ = client_and_session
    headers = register(client, "auto_tapped")

    in_bucket = capture(client, headers, "cap-1", "BigBasket", 0, "Need")
    other_bucket = capture(client, headers, "cap-2", "Swiggy", 1, "Need")
    unknown = capture(client, headers, "cap-3", "Alex Store", 2, "Want")
    savings = capture(client, headers, "cap-4", "Swiggy", 3, "Savings")

    # The rule agrees with the tapped bucket: it picks the category inside it.
    assert (in_bucket["bucket"], in_bucket["category"]) == ("Needs", "Groceries")
    # The rule points to another bucket: the user's bucket wins and no category is guessed.
    assert (other_bucket["bucket"], other_bucket["category"]) == ("Needs", "Other Needs")
    assert (unknown["bucket"], unknown["category"]) == ("Wants", "Other Wants")
    assert (savings["bucket"], savings["category"]) == ("Savings", "Other Savings")


def test_bucket_tapped_after_upload_replaces_the_automatic_one_once(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "auto_late_tap")

    first = capture(client, headers, "cap-1", "Swiggy", 0)
    assert (first["bucket"], first["category"]) == ("Wants", "Food Delivery")
    ledger_id, version, _, _ = row_for(session_factory, "cap-1")
    assert version == 1

    # The popup tap reaches the server after the capture was already stored.
    tapped = capture(client, headers, "cap-1", "Swiggy", 0, "Need")
    assert tapped["status"] == "duplicate"
    assert (tapped["bucket"], tapped["category"]) == ("Needs", "Other Needs")

    # A further re-send with a different bucket must not change the user's choice.
    again = capture(client, headers, "cap-1", "Swiggy", 0, "Want")
    assert (again["bucket"], again["category"]) == ("Needs", "Other Needs")

    same_ledger_id, _, bucket, category = row_for(session_factory, "cap-1")
    assert same_ledger_id == ledger_id
    assert (bucket, category) == ("Needs", "Other Needs")
    assert len(ledger(client, headers)) == 1


def test_late_tap_that_agrees_with_the_automatic_bucket_keeps_the_category(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "auto_same_tap")

    capture(client, headers, "cap-1", "Swiggy", 0)
    tapped = capture(client, headers, "cap-1", "Swiggy", 0, "Want")

    assert (tapped["bucket"], tapped["category"]) == ("Wants", "Food Delivery")
    assert row_for(session_factory, "cap-1")[1] == 1  # nothing was rewritten


def test_late_tap_on_an_uncategorized_row_still_fills_it(client_and_session):
    client, _ = client_and_session
    headers = register(client, "auto_late_fill")

    capture(client, headers, "cap-1", "Alex Store", 0)
    tapped = capture(client, headers, "cap-1", "Alex Store", 0, "Need")

    assert (tapped["bucket"], tapped["category"]) == ("Needs", "Other Needs")


def test_resent_capture_never_overwrites_a_category_the_user_saved(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "auto_user_wins")

    capture(client, headers, "cap-1", "Swiggy", 0)
    row = ledger(client, headers)[0]

    # The user changes the category in Transactions through the normal versioned save.
    edited = {**row, "bucket": "Needs", "category": "Groceries"}
    res = client.post(
        "/api/user/data",
        json={"ledgerChanges": {"edits": [
            {"ledgerId": row["ledgerId"], "rowVersion": row["rowVersion"], "expense": edited},
        ]}},
        headers=headers,
    )
    assert res.status_code == 200

    # The phone re-sends the same capture, without and then with a popup tap.
    plain = capture(client, headers, "cap-1", "Swiggy", 0)
    tapped = capture(client, headers, "cap-1", "Swiggy", 0, "Want")
    assert (plain["bucket"], plain["category"]) == ("Needs", "Groceries")
    assert (tapped["bucket"], tapped["category"]) == ("Needs", "Groceries")

    rows = ledger(client, headers)
    assert len(rows) == 1
    assert rows[0]["ledgerId"] == row["ledgerId"]
    assert (rows[0]["bucket"], rows[0]["category"]) == ("Needs", "Groceries")
    assert row_for(session_factory, "cap-1")[0] == row["ledgerId"]


def test_categorizer_error_still_saves_the_capture_and_logs_nothing_sensitive(client_and_session, caplog):
    client, _ = client_and_session
    headers = register(client, "auto_error")

    with patch("backend.routers.ingest.confident_category", side_effect=RuntimeError("secret payee text")):
        with caplog.at_level(logging.WARNING, logger="backend.routers.ingest"):
            plain = capture(client, headers, "cap-1", "Swiggy", 0)
            tapped = capture(client, headers, "cap-2", "BigBasket", 1, "Need")
            late = capture(client, headers, "cap-1", "Swiggy", 0, "Want")

    assert plain["status"] == "stored"
    assert (plain["bucket"], plain["category"]) == ("Uncategorized", "Uncategorized")
    assert tapped["status"] == "stored"
    assert (tapped["bucket"], tapped["category"]) == ("Needs", "Other Needs")
    assert (late["bucket"], late["category"]) == ("Wants", "Other Wants")
    assert len(ledger(client, headers)) == 2

    assert "RuntimeError" in caplog.text
    for sensitive in ("secret payee text", "Swiggy", "BigBasket", "XXXX1234", "450"):
        assert sensitive not in caplog.text


# --- "Auto" tag: GET /api/categorization/suggestions lists rows the app categorized ---

INFO_URL = "/api/categorization/suggestions"


def category_info(client, headers):
    res = client.get(INFO_URL, headers=headers)
    assert res.status_code == 200
    # The stored bank message must never reach the browser.
    for sensitive in ("raw_text", "rawText", "XXXX1234", "Transaction Alert"):
        assert sensitive not in res.text
    body = res.json()
    return (
        {item["ledgerId"]: item for item in body["autoCategorized"]},
        {item["ledgerId"]: item for item in body["suggestions"]},
    )


def save_edit(client, headers, row, **changes):
    res = client.post(
        "/api/user/data",
        json={"ledgerChanges": {"edits": [
            {"ledgerId": row["ledgerId"], "rowVersion": row["rowVersion"], "expense": {**row, **changes}},
        ]}},
        headers=headers,
    )
    assert res.status_code == 200
    return next(item for item in res.json()["expenses"] if item["ledgerId"] == row["ledgerId"])


def test_auto_tag_lists_only_rows_the_app_categorized(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "tag_user")
    other_user = register(client, "tag_other_user")

    capture(client, headers, "cap-auto", "Swiggy Instamart", 0)
    capture(client, headers, "cap-tap-in", "BigBasket", 1, "Need")  # tapped bucket, app picked the category
    capture(client, headers, "cap-tap-other", "Swiggy", 2, "Need")  # user's bucket won: Other Needs
    capture(client, headers, "cap-unknown", "Alex Store", 3)
    capture(client, headers, "cap-medium", "BLINKITCOMMERCE", 4)
    # A row typed in by hand has no bank message, so it can never be "Auto".
    manual = client.post(
        "/api/user/data",
        json={"ledgerChanges": {"creates": [{"key": "manual-1", "expense": {
            "amount": 100, "bucket": "Wants", "category": "Food Delivery", "date": "2026-12-01", "note": "Swiggy",
        }}]}},
        headers=headers,
    )
    assert manual.status_code == 200

    ids = {name: row_for(session_factory, name)[0] for name in
           ("cap-auto", "cap-tap-in", "cap-tap-other", "cap-unknown", "cap-medium")}
    auto, suggestions = category_info(client, headers)

    assert set(auto) == {ids["cap-auto"], ids["cap-tap-in"]}
    assert (auto[ids["cap-auto"]]["bucket"], auto[ids["cap-auto"]]["category"]) == ("Needs", "Groceries")
    assert (auto[ids["cap-tap-in"]]["bucket"], auto[ids["cap-tap-in"]]["category"]) == ("Needs", "Groceries")
    # The Suggested badge stays for medium-confidence matches only.
    assert set(suggestions) == {ids["cap-medium"]}

    assert category_info(client, other_user) == ({}, {})


def test_auto_tag_goes_away_when_the_user_changes_the_category(client_and_session):
    client, _ = client_and_session
    headers = register(client, "tag_edit_user")

    capture(client, headers, "cap-1", "Swiggy", 0)
    row = ledger(client, headers)[0]
    assert set(category_info(client, headers)[0]) == {row["ledgerId"]}

    # Saving with nothing changed is not an edit: the tag stays.
    row = save_edit(client, headers, row)
    assert row["rowVersion"] == 1
    assert set(category_info(client, headers)[0]) == {row["ledgerId"]}

    # Changing the category removes the tag, and the app does not suggest its own choice again.
    row = save_edit(client, headers, row, bucket="Wants", category="Dining Out")
    assert category_info(client, headers) == ({}, {})

    # Setting it back by hand is the user's choice now: the tag does not come back.
    row = save_edit(client, headers, row, bucket="Wants", category="Food Delivery")
    assert category_info(client, headers) == ({}, {})
    row = save_edit(client, headers, row, bucket="Wants", category="Dining Out")

    # The edit updated the same payment.
    rows = ledger(client, headers)
    assert len(rows) == 1
    assert rows[0]["ledgerId"] == row["ledgerId"]
    assert (rows[0]["bucket"], rows[0]["category"]) == ("Wants", "Dining Out")


def test_auto_tag_check_failure_never_breaks_the_ledger(client_and_session, caplog):
    client, _ = client_and_session
    headers = register(client, "tag_error_user")
    capture(client, headers, "cap-1", "Swiggy", 0)

    with patch("backend.routers.categorization.confident_category", side_effect=RuntimeError("secret payee text")):
        with caplog.at_level(logging.WARNING, logger="backend.routers.categorization"):
            auto, _ = category_info(client, headers)

    assert auto == {}
    assert "RuntimeError" in caplog.text
    for sensitive in ("secret payee text", "Swiggy", "XXXX1234"):
        assert sensitive not in caplog.text


def test_confirmed_suggestion_is_the_users_choice_not_auto(client_and_session):
    client, _ = client_and_session
    headers = register(client, "tag_confirm_user")

    capture(client, headers, "cap-1", "BLINKITCOMMERCE", 0)  # medium confidence: suggestion only
    row = ledger(client, headers)[0]
    auto, suggestions = category_info(client, headers)
    assert auto == {} and set(suggestions) == {row["ledgerId"]}

    suggestion = suggestions[row["ledgerId"]]
    save_edit(client, headers, row, bucket=suggestion["bucket"], category=suggestion["category"])

    assert category_info(client, headers) == ({}, {})
