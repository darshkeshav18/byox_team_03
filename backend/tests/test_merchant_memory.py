"""Workstream B tests: "Remember for future payments" (per-user merchant memory). Synthetic data only."""

import logging
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from backend import models
from backend.database import create_db_engine
from backend.services.categorizer.identity import merchant_identity
from backend.tests.test_ingest_auto_categorization import (  # noqa: F401 (client_and_session is a fixture)
    capture,
    client_and_session,
    ledger,
    register,
    row_for,
    save_edit,
)

INFO_URL = "/api/categorization/suggestions"
REMEMBER_URL = "/api/categorization/remember"


def info(client, headers):
    res = client.get(INFO_URL, headers=headers)
    assert res.status_code == 200
    for sensitive in ("raw_text", "rawText", "XXXX1234", "Transaction Alert"):
        assert sensitive not in res.text
    body = res.json()
    return {name: {item["ledgerId"]: item for item in body[name]} for name in ("suggestions", "autoCategorized", "rememberable")}


def remember(client, headers, row, expected_status=200):
    res = client.post(
        REMEMBER_URL,
        json={"ledgerId": row["ledgerId"], "bucket": row["bucket"], "category": row["category"]},
        headers=headers,
    )
    assert res.status_code == expected_status, res.text
    return res.json()


def by_note(rows):
    return {row["note"]: row for row in rows}


def saved_preferences(session_factory):
    with session_factory() as db:
        return {
            (row.user_id, row.merchant_key): (row.bucket, row.category)
            for row in db.query(models.MerchantPreference).all()
        }


def test_merchant_identity_is_stable_and_never_a_generic_word():
    assert merchant_identity("Campus Café Pvt. Ltd.") == "campus cafe"
    assert merchant_identity("CAMPUS CAFE") == "campus cafe"
    assert merchant_identity("campus-cafe") == "campus cafe"
    assert merchant_identity("campuscafe.pay@okbank") == "campuscafe pay"
    assert merchant_identity("Alex Store") == "alex store"
    assert merchant_identity("BLINKITCOMMERCE") == "blinkitcommerce"
    # A generic clue alone could match unrelated shops, so it is never an identity.
    for generic in ("Mart", "MART", "Medical Store", "The Pharmacy", "General Stores", "UPI Payment", "Cafe"):
        assert merchant_identity(generic) is None, generic
    for unusable in (None, "", "  ", "ab", "9876543210", "12 34", "x" * 200):
        assert merchant_identity(unusable) is None, unusable


def test_confirming_a_weak_suggestion_teaches_future_payments(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_weak")

    # A run-together name is only a weak match: saved as Uncategorized with a suggestion.
    first = capture(client, headers, "cap-1", "BLINKITCOMMERCE", 0)
    assert (first["bucket"], first["category"]) == ("Uncategorized", "Uncategorized")
    row = ledger(client, headers)[0]
    found = info(client, headers)
    suggestion = found["suggestions"][row["ledgerId"]]
    assert found["rememberable"][row["ledgerId"]]["merchant"] == "blinkitcommerce"

    # The user confirms it with "Remember for future payments" ticked.
    row = save_edit(client, headers, row, bucket=suggestion["bucket"], category=suggestion["category"])
    answer = remember(client, headers, row)
    assert answer == {"remembered": True, "merchant": "blinkitcommerce", "bucket": "Needs", "category": "Groceries"}

    # The next payment to the same merchant is categorized automatically.
    second = capture(client, headers, "cap-2", "BLINKITCOMMERCE", 5)
    assert (second["status"], second["action"]) == ("stored", "auto_filed")
    assert (second["bucket"], second["category"]) == ("Needs", "Groceries")

    rows = ledger(client, headers)
    assert len(rows) == 2
    second_id = row_for(session_factory, "cap-2")[0]
    found = info(client, headers)
    assert set(found["autoCategorized"]) == {second_id}
    assert found["suggestions"] == {}

    # Retrying the same capture creates no duplicate and changes nothing.
    retry = capture(client, headers, "cap-2", "BLINKITCOMMERCE", 5)
    assert retry["status"] == "duplicate"
    assert len(ledger(client, headers)) == 2
    assert row_for(session_factory, "cap-2") == (second_id, 1, "Needs", "Groceries")


def test_an_uncategorized_payment_can_teach_a_custom_category(client_and_session):
    client, _ = client_and_session
    headers = register(client, "memory_uncategorized")

    first = capture(client, headers, "cap-1", "Campus Cafe", 0)
    assert (first["bucket"], first["category"]) == ("Uncategorized", "Uncategorized")
    row = ledger(client, headers)[0]
    assert info(client, headers)["suggestions"] == {}

    row = save_edit(client, headers, row, bucket="Wants", category="Eating Out")
    assert remember(client, headers, row)["merchant"] == "campus cafe"

    # The bank may write the same name differently next time.
    second = capture(client, headers, "cap-2", "CAMPUS CAFE", 5)
    assert (second["bucket"], second["category"]) == ("Wants", "Eating Out")

    # Both payments can still be edited afterwards, through the normal versioned save.
    rows = ledger(client, headers)
    newest = next(item for item in rows if item["ledgerId"] != row["ledgerId"])
    newest = save_edit(client, headers, newest, bucket="Needs", category="Groceries")
    row = save_edit(client, headers, row, bucket="Wants", category="Dining Out")
    current = {item["ledgerId"]: (item["bucket"], item["category"]) for item in ledger(client, headers)}
    assert current == {newest["ledgerId"]: ("Needs", "Groceries"), row["ledgerId"]: ("Wants", "Dining Out")}


def test_unticking_the_box_changes_only_the_current_payment(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_unticked")

    capture(client, headers, "cap-1", "Campus Cafe", 0)
    row = ledger(client, headers)[0]
    # Box unticked: the browser saves the category and never calls the remember endpoint.
    row = save_edit(client, headers, row, bucket="Wants", category="Eating Out")

    second = capture(client, headers, "cap-2", "Campus Cafe", 5)
    assert (second["bucket"], second["category"]) == ("Uncategorized", "Uncategorized")
    assert saved_preferences(session_factory) == {}
    kept = next(item for item in ledger(client, headers) if item["ledgerId"] == row["ledgerId"])
    assert (kept["bucket"], kept["category"]) == ("Wants", "Eating Out")


def test_preferences_are_private_to_each_user(client_and_session):
    client, session_factory = client_and_session
    first_user = register(client, "memory_owner")
    second_user = register(client, "memory_stranger")

    capture(client, first_user, "cap-1", "Campus Cafe", 0)
    row = save_edit(client, first_user, ledger(client, first_user)[0], bucket="Wants", category="Eating Out")
    remember(client, first_user, row)

    # The second user pays the same merchant: nothing is inherited.
    theirs = capture(client, second_user, "cap-1", "Campus Cafe", 1)
    assert (theirs["bucket"], theirs["category"]) == ("Uncategorized", "Uncategorized")
    assert info(client, second_user)["suggestions"] == {}

    # The second user cannot remember through the first user's payment either.
    remember(client, second_user, row, expected_status=404)

    # Each user keeps their own, different choice for the same merchant.
    their_row = save_edit(client, second_user, ledger(client, second_user)[0], bucket="Needs", category="Groceries")
    remember(client, second_user, their_row)
    assert capture(client, first_user, "cap-2", "Campus Cafe", 5)["category"] == "Eating Out"
    assert capture(client, second_user, "cap-2", "Campus Cafe", 6)["category"] == "Groceries"
    assert sorted(saved_preferences(session_factory).values()) == [("Needs", "Groceries"), ("Wants", "Eating Out")]


def test_changing_a_preference_affects_future_payments_only(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_change")

    capture(client, headers, "cap-1", "Campus Cafe", 0)
    first = save_edit(client, headers, ledger(client, headers)[0], bucket="Wants", category="Eating Out")
    remember(client, headers, first)
    capture(client, headers, "cap-2", "Campus Cafe", 5)

    # The user re-files the second payment and asks to remember the new choice.
    second = next(item for item in ledger(client, headers) if item["ledgerId"] != first["ledgerId"])
    second = save_edit(client, headers, second, bucket="Needs", category="Groceries")
    remember(client, headers, second)
    assert list(saved_preferences(session_factory).values()) == [("Needs", "Groceries")]  # updated, not duplicated

    third = capture(client, headers, "cap-3", "Campus Cafe", 10)
    assert (third["bucket"], third["category"]) == ("Needs", "Groceries")

    # Earlier payments stay exactly as they were.
    current = {item["ledgerId"]: (item["bucket"], item["category"]) for item in ledger(client, headers)}
    assert current[first["ledgerId"]] == ("Wants", "Eating Out")
    assert current[second["ledgerId"]] == ("Needs", "Groceries")
    assert row_for(session_factory, "cap-1")[1] == first["rowVersion"]


def test_order_is_explicit_tap_then_memory_then_rules(client_and_session):
    client, _ = client_and_session
    headers = register(client, "memory_order")

    # Memory beats a confident rule: the rules say Swiggy is Wants / Food Delivery.
    auto = capture(client, headers, "cap-1", "Swiggy", 0)
    assert (auto["bucket"], auto["category"]) == ("Wants", "Food Delivery")
    row = save_edit(client, headers, ledger(client, headers)[0], bucket="Needs", category="Groceries")
    remember(client, headers, row)
    assert (capture(client, headers, "cap-2", "Swiggy", 5)["category"]) == "Groceries"

    # A bucket tapped for this payment comes first: memory from another bucket is not used.
    tapped_other = capture(client, headers, "cap-3", "Swiggy", 10, "Want")
    assert (tapped_other["bucket"], tapped_other["category"]) == ("Wants", "Food Delivery")
    # A tap that agrees with the remembered bucket gets the remembered category.
    tapped_same = capture(client, headers, "cap-4", "Swiggy", 15, "Need")
    assert (tapped_same["bucket"], tapped_same["category"]) == ("Needs", "Groceries")
    # A tap that arrives after the upload still wins over the remembered bucket.
    capture(client, headers, "cap-5", "Swiggy", 20)
    late = capture(client, headers, "cap-5", "Swiggy", 20, "Savings")
    assert (late["bucket"], late["category"]) == ("Savings", "Other Savings")

    # No memory for this merchant: the existing rules and Uncategorized behaviour are unchanged.
    assert capture(client, headers, "cap-6", "Netflix", 25)["category"] == "OTT Subscriptions"
    assert capture(client, headers, "cap-7", "Alex Store", 30)["category"] == "Uncategorized"


def test_older_payments_are_offered_the_remembered_category_but_not_changed(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_history")

    capture(client, headers, "cap-old", "Campus Cafe", 0)
    capture(client, headers, "cap-new", "Campus Cafe", 5)
    rows = ledger(client, headers)
    old_id = row_for(session_factory, "cap-old")[0]
    new_row = next(item for item in rows if item["ledgerId"] != old_id)

    new_row = save_edit(client, headers, new_row, bucket="Wants", category="Eating Out")
    remember(client, headers, new_row)

    assert row_for(session_factory, "cap-old")[1:] == (1, "Uncategorized", "Uncategorized")
    suggestion = info(client, headers)["suggestions"][old_id]
    assert (suggestion["bucket"], suggestion["category"], suggestion["source"]) == ("Wants", "Eating Out", "history")


def test_remember_is_refused_when_it_would_be_wrong(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_refused")

    assert client.post(REMEMBER_URL, json={"ledgerId": "a" * 32, "bucket": "Wants", "category": "Shopping"}).status_code in (401, 403)

    capture(client, headers, "cap-1", "Campus Cafe", 0)
    capture(client, headers, "cap-2", "Mart", 1)  # a generic name: cannot be identified
    rows = by_note(ledger(client, headers))
    assert set(info(client, headers)["rememberable"]) == {rows["Campus Cafe"]["ledgerId"]}

    # Still Uncategorized: nothing to remember.
    remember(client, headers, rows["Campus Cafe"], expected_status=400)
    # The category named in the request is not the one saved on the payment.
    remember(client, headers, {**rows["Campus Cafe"], "bucket": "Wants", "category": "Eating Out"}, expected_status=409)
    # Unknown payment.
    remember(client, headers, {"ledgerId": "f" * 32, "bucket": "Wants", "category": "Shopping"}, expected_status=404)

    # A payment whose merchant cannot be identified can still be categorized normally.
    mart = save_edit(client, headers, rows["Mart"], bucket="Needs", category="Groceries")
    assert (mart["bucket"], mart["category"]) == ("Needs", "Groceries")
    remember(client, headers, mart, expected_status=422)
    assert capture(client, headers, "cap-3", "Mart", 5)["category"] == "Uncategorized"

    # A payment typed in by hand has no bank message to identify a merchant from.
    res = client.post(
        "/api/user/data",
        json={"ledgerChanges": {"creates": [{"key": "manual-1", "expense": {
            "amount": 100, "bucket": "Wants", "category": "Eating Out", "date": "2026-12-01", "note": "Campus Cafe",
        }}]}},
        headers=headers,
    )
    manual = next(item for item in res.json()["expenses"] if item["note"] == "Campus Cafe" and item["category"] == "Eating Out")
    remember(client, headers, manual, expected_status=422)

    assert saved_preferences(session_factory) == {}


def test_a_retry_never_undoes_a_category_the_user_saved_and_remembered(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_retry")

    capture(client, headers, "cap-1", "Swiggy", 0)
    row = save_edit(client, headers, ledger(client, headers)[0], bucket="Needs", category="Groceries")
    remember(client, headers, row)

    for tap in (None, "Want", "Savings"):
        again = capture(client, headers, "cap-1", "Swiggy", 0, tap)
        assert again["status"] == "duplicate"
        assert (again["bucket"], again["category"]) == ("Needs", "Groceries")
    assert len(ledger(client, headers)) == 1
    assert row_for(session_factory, "cap-1") == (row["ledgerId"], row["rowVersion"], "Needs", "Groceries")


def test_memory_failure_never_stops_a_capture(client_and_session, caplog, monkeypatch):
    client, _ = client_and_session
    headers = register(client, "memory_failure")
    # Alembic's logging setup, run by migration tests earlier in the session, switches existing loggers off.
    monkeypatch.setattr(logging.getLogger("backend.routers.ingest"), "disabled", False)

    with patch("backend.routers.ingest.remembered_category", side_effect=RuntimeError("secret payee text")):
        with caplog.at_level(logging.WARNING, logger="backend.routers.ingest"):
            known = capture(client, headers, "cap-1", "Swiggy", 0)
            unknown = capture(client, headers, "cap-2", "Campus Cafe", 1, "Need")

    # The rules still apply, and both payments are saved.
    assert (known["status"], known["bucket"], known["category"]) == ("stored", "Wants", "Food Delivery")
    assert (unknown["status"], unknown["bucket"], unknown["category"]) == ("stored", "Needs", "Other Needs")
    assert len(ledger(client, headers)) == 2
    assert "RuntimeError" in caplog.text
    for sensitive in ("secret payee text", "Swiggy", "Campus", "XXXX1234"):
        assert sensitive not in caplog.text


def test_migration_adds_and_removes_the_preferences_table(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'memory_migration.db'}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    def tables():
        engine = create_db_engine(db_url)
        try:
            return set(inspect(engine).get_table_names())
        finally:
            engine.dispose()

    command.upgrade(cfg, "head")
    assert "merchant_preferences" in tables()

    command.downgrade(cfg, "0004_chat_keyword_search")
    remaining = tables()
    assert "merchant_preferences" not in remaining
    assert {"users", "transactions", "capture_aliases"} <= remaining

    command.upgrade(cfg, "head")
    assert "merchant_preferences" in tables()


def test_app_keeps_working_before_the_migration_has_been_run(client_and_session):
    """The code can reach a database that does not have the new table yet."""
    client, session_factory = client_and_session
    headers = register(client, "memory_no_table")
    with session_factory() as db:
        models.MerchantPreference.__table__.drop(bind=db.get_bind())

    # Payments are still captured and categorized by the rules, exactly as before.
    known = capture(client, headers, "cap-1", "Swiggy", 0)
    unknown = capture(client, headers, "cap-2", "Campus Cafe", 1)
    late = capture(client, headers, "cap-2", "Campus Cafe", 1, "Need")
    assert (known["status"], known["bucket"], known["category"]) == ("stored", "Wants", "Food Delivery")
    assert (unknown["status"], unknown["category"]) == ("stored", "Uncategorized")
    assert (late["bucket"], late["category"]) == ("Needs", "Other Needs")

    # The ledger and its suggestions still load, and normal edits still save.
    rows = by_note(ledger(client, headers))
    assert len(rows) == 2
    assert set(info(client, headers)["autoCategorized"]) == {rows["Swiggy"]["ledgerId"]}
    edited = save_edit(client, headers, rows["Campus Cafe"], bucket="Wants", category="Eating Out")

    # Only remembering is unavailable, and it says so instead of crashing.
    res = client.post(
        REMEMBER_URL,
        json={"ledgerId": edited["ledgerId"], "bucket": "Wants", "category": "Eating Out"},
        headers=headers,
    )
    assert res.status_code == 503
    after = by_note(ledger(client, headers))
    assert len(after) == 2
    assert (after["Campus Cafe"]["bucket"], after["Campus Cafe"]["category"]) == ("Wants", "Eating Out")


def test_merchant_identity_ignores_the_reference_number_banks_add():
    # The same merchant with a different reference on every payment is still one merchant.
    assert merchant_identity("Campus Cafe Refno 111122223333") == "campus cafe"
    assert merchant_identity("CAMPUS CAFE Refno 999988887777") == "campus cafe"
    for text in (
        "Campus Cafe Ref No. 123456789012",
        "Campus Cafe Ref:123456",
        "Campus Cafe Reference Number 12345678",
        "Campus Cafe UTR 123456789012",
        "Campus Cafe RRN-123456789012",
        "Campus Cafe Txn ID 12345678",
        "Campus Cafe 123456789012",
    ):
        assert merchant_identity(text) == "campus cafe", text
    # Short numbers and letters-with-digits that belong to a name are kept.
    assert merchant_identity("Tata 1mg") == "tata 1mg"
    assert merchant_identity("Studio 54") == "studio 54"
    assert merchant_identity("Prefab 12345 Homes") == "prefab 12345 homes"
    # Nothing but a reference is not a merchant.
    assert merchant_identity("Refno 111122223333") is None
    assert merchant_identity("Mart Refno 111122223333") is None


def test_remembering_works_when_the_bank_adds_a_different_reference_each_time(client_and_session):
    client, session_factory = client_and_session
    headers = register(client, "memory_refno")
    other_user = register(client, "memory_refno_other")

    first = capture(client, headers, "cap-1", "Campus Cafe Refno 111122223333", 0)
    assert (first["bucket"], first["category"]) == ("Uncategorized", "Uncategorized")
    row = ledger(client, headers)[0]
    assert info(client, headers)["rememberable"][row["ledgerId"]]["merchant"] == "campus cafe"

    row = save_edit(client, headers, row, bucket="Wants", category="Eating Out")
    assert remember(client, headers, row)["merchant"] == "campus cafe"
    assert [key for _, key in saved_preferences(session_factory)] == ["campus cafe"]

    # The next payment carries a different reference number, and is still recognised.
    second = capture(client, headers, "cap-2", "CAMPUS CAFE Refno 999988887777", 5)
    assert (second["status"], second["action"]) == ("stored", "auto_filed")
    assert (second["bucket"], second["category"]) == ("Wants", "Eating Out")

    # A different merchant is not caught by it, and neither is another user.
    assert capture(client, headers, "cap-3", "Campus Books Refno 555566667777", 10)["category"] == "Uncategorized"
    assert capture(client, other_user, "cap-1", "Campus Cafe Refno 444433332222", 11)["category"] == "Uncategorized"

    # A known brand with a reference number is still categorized by the rules.
    brand = capture(client, headers, "cap-4", "Swiggy Refno 123412341234", 15)
    assert (brand["bucket"], brand["category"]) == ("Wants", "Food Delivery")
    assert len(ledger(client, headers)) == 4
