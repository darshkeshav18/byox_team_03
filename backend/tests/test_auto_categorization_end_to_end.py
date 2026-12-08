"""Workstream B end-to-end test: capture -> automatic category -> user edit -> still there later.

Synthetic data only. "Refresh" and "reopening the app" are a new load of the
user's data; "signing out and back in" is a new sign-in with a new token.
"""

from unittest.mock import patch

from backend.tests.test_ingest_auto_categorization import (  # noqa: F401 (client_and_session is a fixture)
    capture,
    category_info,
    client_and_session,
    ledger,
    register,
    row_for,
    save_edit,
)

PASSWORD = "Password123!"


def sign_in_again(client, username):
    res = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def by_note(rows):
    return {row["note"]: row for row in rows}


def test_complete_flow_from_capture_to_a_correction_that_persists(client_and_session):
    client, session_factory = client_and_session
    username = "flow_user"
    headers = register(client, username)

    # a) A recognized merchant is categorized automatically, with no Confirm step.
    known = capture(client, headers, "cap-known", "Swiggy Instamart", 0)
    assert (known["status"], known["bucket"], known["category"]) == ("stored", "Needs", "Groceries")

    # b) An unknown merchant is still saved, as Uncategorized.
    unknown = capture(client, headers, "cap-unknown", "Alex Store", 1)
    assert (unknown["status"], unknown["bucket"], unknown["category"]) == ("stored", "Uncategorized", "Uncategorized")

    # c) A bucket tapped in the popup is respected, with the upload and after it.
    tapped = capture(client, headers, "cap-tapped", "Zomato", 2, "Need")
    assert (tapped["bucket"], tapped["category"]) == ("Needs", "Other Needs")
    capture(client, headers, "cap-late", "Netflix", 3)
    late = capture(client, headers, "cap-late", "Netflix", 3, "Need")
    assert (late["status"], late["bucket"], late["category"]) == ("duplicate", "Needs", "Other Needs")

    # e) A categorizer error still saves the payment.
    with patch("backend.routers.ingest.confident_category", side_effect=RuntimeError("boom")):
        failed = capture(client, headers, "cap-error", "BigBasket", 4)
    assert (failed["status"], failed["bucket"], failed["category"]) == ("stored", "Uncategorized", "Uncategorized")

    rows = by_note(ledger(client, headers))
    assert set(rows) == {"Swiggy Instamart", "Alex Store", "Zomato", "Netflix", "BigBasket"}
    assert (rows["Swiggy Instamart"]["bucket"], rows["Swiggy Instamart"]["category"]) == ("Needs", "Groceries")
    ledger_ids = {note: row["ledgerId"] for note, row in rows.items()}
    assert len(set(ledger_ids.values())) == 5

    auto, suggestions = category_info(client, headers)
    assert set(auto) == {ledger_ids["Swiggy Instamart"]}
    # The payment saved during the categorizer error can still be fixed with one tap later.
    assert set(suggestions) == {ledger_ids["BigBasket"]}

    # d) The user corrects two payments through the normal versioned save.
    corrected = save_edit(client, headers, rows["Swiggy Instamart"], bucket="Wants", category="Dining Out")
    filled = save_edit(client, headers, rows["Alex Store"], bucket="Needs", category="Rent")
    assert corrected["ledgerId"] == ledger_ids["Swiggy Instamart"]
    assert corrected["rowVersion"] == rows["Swiggy Instamart"]["rowVersion"] + 1
    assert filled["ledgerId"] == ledger_ids["Alex Store"]

    def assert_corrections_are_still_there(current_headers):
        current = by_note(ledger(client, current_headers))
        assert {note: row["ledgerId"] for note, row in current.items()} == ledger_ids  # same payments, none added
        assert (current["Swiggy Instamart"]["bucket"], current["Swiggy Instamart"]["category"]) == ("Wants", "Dining Out")
        assert (current["Alex Store"]["bucket"], current["Alex Store"]["category"]) == ("Needs", "Rent")
        assert (current["Zomato"]["bucket"], current["Zomato"]["category"]) == ("Needs", "Other Needs")
        assert (current["Netflix"]["bucket"], current["Netflix"]["category"]) == ("Needs", "Other Needs")
        current_auto, _ = category_info(client, current_headers)
        assert current_auto == {}  # the corrected row is the user's choice now

    assert_corrections_are_still_there(headers)  # after a refresh
    assert_corrections_are_still_there(headers)  # after closing and reopening the app

    # The phone re-sends the old captures: nothing the user saved may change.
    for capture_id, payee, minute, tap in [
        ("cap-known", "Swiggy Instamart", 0, None),
        ("cap-known", "Swiggy Instamart", 0, "Need"),
        ("cap-unknown", "Alex Store", 1, "Want"),
    ]:
        assert capture(client, headers, capture_id, payee, minute, tap)["status"] == "duplicate"
    assert_corrections_are_still_there(headers)

    # After signing out and back in.
    assert_corrections_are_still_there(sign_in_again(client, username))

    # The database agrees: same ledger_id, the row was updated in place.
    assert row_for(session_factory, "cap-known") == (ledger_ids["Swiggy Instamart"], 2, "Wants", "Dining Out")


def test_out_of_date_edit_is_refused_and_changes_nothing(client_and_session):
    client, _ = client_and_session
    headers = register(client, "flow_stale_user")
    capture(client, headers, "cap-1", "Swiggy", 0)
    row = ledger(client, headers)[0]
    save_edit(client, headers, row, bucket="Wants", category="Dining Out")

    # A second save that still carries the old version (for example from another open tab).
    stale = client.post(
        "/api/user/data",
        json={"ledgerChanges": {"edits": [{
            "ledgerId": row["ledgerId"], "rowVersion": row["rowVersion"],
            "expense": {**row, "bucket": "Needs", "category": "Groceries"},
        }]}},
        headers=headers,
    )
    assert stale.status_code == 409

    rows = ledger(client, headers)
    assert len(rows) == 1
    assert (rows[0]["ledgerId"], rows[0]["bucket"], rows[0]["category"]) == (row["ledgerId"], "Wants", "Dining Out")
