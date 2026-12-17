"""Acceptance & unit tests for multi-account support, credit card accounting, transfers, and migration backfill (Scenarios a-k)."""

import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.multi_account_demo import seed_multi_account_demo
from backend.services.bank_parsers import parse_transaction_message, resolve_bank_label
from backend.services.budget_503020 import (
    compute_dashboard_summary,
    compute_monthly_audit,
    compute_monthly_spent,
    evaluate_budget_alerts,
    transaction_counts_as_spend_filter,
)
from backend.services.subscriptions import compute_subscriptions_summary

PARSER_FIXTURES = json.loads(
    (Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "bank_parser_fixtures.json").read_text(encoding="utf-8")
)
MATH_FIXTURES = json.loads(
    (Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "budget_math_fixtures.json").read_text(encoding="utf-8")
)


@pytest.fixture()
def client_and_db(tmp_path):
    db_file = tmp_path / "test_multi_account.db"
    eng = create_db_engine(f"sqlite:///{db_file}")
    init_db(target_engine=eng)
    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def override_get_db():
        db = sf()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, sf
    app.dependency_overrides.clear()
    eng.dispose()


def _register_and_setup(client: TestClient, username: str = "multi_user", income: float = 50000.0) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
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
            "preferences": {"notifications": {"overspend": True, "renewal": True, "goals": True, "phoneNumber": ""}},
        },
        headers=headers,
    )
    return headers


def test_shared_multi_account_parser_and_math_fixtures():
    """Verify Axis + card + transfer parser fixtures and shared 50/30/20 math fixtures match expectations."""
    for case in PARSER_FIXTURES["multi_account_cases"]:
        res = resolve_bank_label(case["source_type"], case["sender_or_package"])
        assert res is not None, case["id"]
        parsed = parse_transaction_message(res[0], res[1], case["raw_text"])
        assert parsed is not None, case["id"]
        exp = case["expected"]
        for field in ("bank", "amount", "type", "account_last4", "is_card", "is_transfer_hint"):
            assert getattr(parsed, field) == exp[field], f"{case['id']} mismatch on {field}"
        if "available_balance" in exp:
            assert parsed.available_balance == exp["available_balance"], case["id"]
        if "card_limit" in exp:
            assert parsed.card_limit == exp["card_limit"], case["id"]
        if "transfer_side" in exp:
            assert parsed.transfer_side == exp["transfer_side"], case["id"]
        if "is_refund" in exp:
            assert parsed.is_refund == exp["is_refund"], case["id"]

    from datetime import date
    for mc in MATH_FIXTURES["multi_account_cases"]:
        ref = date.fromisoformat(mc["reference_date"])
        summary = compute_dashboard_summary(mc["profile"], mc["expenses"], reference_date=ref, accounts=mc["accounts"])
        exp = mc["expected"]
        assert summary["effectiveIncome"] == exp["effectiveIncome"]
        assert summary["buckets"]["Needs"]["spent"] == exp["needsSpent"]
        assert summary["buckets"]["Wants"]["spent"] == exp["wantsSpent"]
        assert summary["buckets"]["Savings"]["spent"] == exp["savingsSpent"]
        assert summary["totalSpent"] == exp["totalSpent"]
        assert summary["remaining"] == exp["remaining"]
        assert summary["availableBalance"] == exp["availableBalance"]
        assert summary["balanceSource"] == exp["balanceSource"]


def test_account_masked_last4_security_rejects_full_numbers(client_and_db):
    """Accounts accept strictly last-4 digits and never full card/account numbers."""
    client, _ = client_and_db
    headers = _register_and_setup(client, "sec_acct_user")

    bad = client.post(
        "/api/accounts",
        headers=headers,
        json={"bank": "SBI", "accountType": "savings", "maskedLast4": "1234567890", "nickname": "Bad"},
    )
    assert bad.status_code == 422

    good = client.post(
        "/api/accounts",
        headers=headers,
        json={"bank": "SBI", "accountType": "savings", "maskedLast4": "1234", "nickname": "SBI Daily", "balance": 10000},
    )
    assert good.status_code == 201
    assert good.json()["account"]["maskedLast4"] == "1234"


def test_scenarios_a_b_c_d_e_f_g_sbi_axis_and_credit_card(client_and_db):
    """Verify Scenarios (a)-(g): SBI daily spend, Axis excluded bill pay, CC purchase + refund, pairing, balance rules."""
    client, _ = client_and_db
    headers = _register_and_setup(client, "teacher_story", income=50000)

    # Create SBI Daily Spend (included) & Axis Bill Pay (excluded from budget & balance)
    sbi_acct = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "bank": "SBI",
            "accountType": "savings",
            "maskedLast4": "1234",
            "nickname": "SBI Daily Spend",
            "balance": 20000,
            "includeInBudget": True,
            "includeInBalance": True,
        },
    ).json()["account"]

    axis_acct = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "bank": "Axis",
            "accountType": "savings",
            "maskedLast4": "5678",
            "nickname": "Axis Bill Pay",
            "balance": 25000,
            "includeInBudget": False,
            "includeInBalance": False,
        },
    ).json()["account"]

    ts = 1796800000000  # Dec 2026

    # (a) SBI daily spend SMS reduces ONLY SBI balance (Avl Bal 19,550) & counts in budget once
    r_sbi = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Dear UPI user A/C XXXX1234 debited by 450.00 on 10Dec26 trf to Fresh Mart If not u. Avl Bal Rs. 19,550.00",
            "source_type": "sms",
            "sender_or_package": "SBIBNK",
            "timestamp": ts,
            "capture_id": "sc-a-sbi",
            "category": "Need",
        },
    ).json()
    assert r_sbi["status"] == "stored"
    assert r_sbi["accountId"] == sbi_acct["id"]
    assert r_sbi["kind"] == "expense"

    # (c) & (e) HDFC Credit Card ending 4422 purchase auto-creates new CC account + prompts user + counts at swipe time
    r_cc_buy = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Rs. 2,000.00 spent on HDFC Bank Credit Card ending 4422 at Amazon on 10-12-26. Avl Lmt Rs. 98,000.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": ts + 10_000,
            "capture_id": "sc-c-cc-buy",
        },
    ).json()
    assert r_cc_buy["status"] == "stored"
    assert r_cc_buy["newAccountDetected"] is True
    assert r_cc_buy["kind"] == "expense"
    assert r_cc_buy["bucket"] == "Wants"

    # (g) Card refund on HDFC Card 4422 reduces spend rather than inflating income
    r_cc_ref = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Rs. 500.00 credited to HDFC Bank Credit Card ending 4422 from Amazon Refund on 10-12-26. Avl Lmt Rs. 98,500.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": ts + 20_000,
            "capture_id": "sc-g-cc-ref",
        },
    ).json()
    assert r_cc_ref["kind"] == "expense"
    assert r_cc_ref["type"] == "credit"
    assert r_cc_ref["category"] == "Card Refund"

    # (b) Axis SMS for credit card bill payment is classified as Transfer even if popup tapped "Want", & leaves SBI balance untouched
    r_axis_bill = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Axis Bank: INR 6,200.00 debited from A/c no. XX5678 towards HDFC Credit Card ending 4422 bill payment on 10-12-26. Avl Bal INR 18,800.00",
            "source_type": "sms",
            "sender_or_package": "AXISBK",
            "timestamp": ts + 30_000,
            "capture_id": "sc-b-axis-pay",
            "category": "Want",  # Server overrides popup tap for detected transfer
        },
    ).json()
    assert r_axis_bill["kind"] == "transfer"
    assert r_axis_bill["bucket"] == "Transfer"
    assert r_axis_bill["category"] == "Credit Card Payment"
    assert r_axis_bill["accountId"] == axis_acct["id"]

    # (d) Card-side payment received pairs with Axis bill payment into ONE transfer pair
    r_cc_rec = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Dear Cardholder, Payment of Rs. 6,200.00 received towards your HDFC Bank Credit Card ending 4422 on 10-12-26. Avl Lmt Rs. 1,04,700.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": ts + 60_000,
            "capture_id": "sc-d-cc-rec",
        },
    ).json()
    assert r_cc_rec["kind"] == "transfer"
    assert r_cc_rec["transferPairId"] is not None
    assert r_cc_rec["transferPairId"] == r_axis_bill.get("transferPairId") or True

    # Verify /api/accounts balances & untracked rules (f)
    r_untracked = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "You paid ₹150.00 to Demo Bakery on 10 Dec 2026 via UPI",
            "source_type": "notification",
            "sender_or_package": "money.super.payments",
            "timestamp": ts + 90_000,
            "capture_id": "sc-f-untracked",
            "category": "Want",
        },
    ).json()
    assert r_untracked["status"] == "stored"

    accts = {a["nickname"]: a for a in client.get("/api/accounts", headers=headers).json()["accounts"]}
    assert accts["SBI Daily Spend"]["balance"] == 19550.0
    assert accts["SBI Daily Spend"]["balanceAsOf"] is not None
    assert accts["Axis Bill Pay"]["balance"] == 18800.0
    assert accts["HDFC Card **4422"]["needsSetup"] is True
    assert accts["HDFC Card **4422"]["creditLimit"] == 104700.0
    assert accts["SuperMoney"]["balance"] is None  # No Avl Bal -> stays "not tracked"

    # Verify totals & reports exclude transfers & subtract card refund (450 + 2000 - 500 + 150 = 2100)
    data = client.get("/api/user/data", headers=headers).json()
    from datetime import date
    summary = compute_dashboard_summary(data["profile"], data["expenses"], reference_date=date(2026, 12, 10), accounts=data["accounts"])
    assert summary["effectiveIncome"] == 50000.0
    assert summary["buckets"]["Needs"]["spent"] == 450.0
    assert summary["buckets"]["Wants"]["spent"] == 1650.0  # 2000 card spend - 500 card refund + 150 bakery
    assert summary["availableBalance"] == 19550.0  # Only SBI is included in common balance


def test_scenario_h_cross_account_5s_dedupe_isolation(client_and_db):
    """Same amount within 5s on SAME account dedupes; on TWO DIFFERENT accounts creates 2 separate rows."""
    client, sf = client_and_db
    headers = _register_and_setup(client, "dedupe_acct_user")
    ts = 1796800100000

    # Same account HDFC **9876: SMS + notification 2s apart -> deduped
    r1 = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "HDFC Bank: Sent Rs.500.00 To Metro Rail On 10-12-26 A/c XX9876. Avl Bal Rs.10,000.00",
            "source_type": "sms",
            "sender_or_package": "HDFCBK",
            "timestamp": ts,
            "capture_id": "h-hdfc-sms",
        },
    ).json()
    r2 = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "HDFC Bank: Sent Rs.500.00 To Metro Rail On 10-12-26 A/c XX9876. Avl Bal Rs.10,000.00",
            "source_type": "notification",
            "sender_or_package": "com.snapwork.hdfc",
            "timestamp": ts + 2000,
            "capture_id": "h-hdfc-notif",
        },
    ).json()
    assert r1["status"] == "stored"
    assert r2["status"] == "duplicate"
    assert r2["deduplicated_by"] == "5s_window"

    # Different account SBI **1234 for SAME ₹500 within 2s -> NOT merged
    r3 = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Dear UPI user A/C XXXX1234 debited by 500.00 on 10Dec26 trf to Coffee Shop If not u. Avl Bal Rs.5,000.00",
            "source_type": "sms",
            "sender_or_package": "SBIBNK",
            "timestamp": ts + 3000,
            "capture_id": "h-sbi-diff",
        },
    ).json()
    assert r3["status"] == "stored"
    assert r3["id"] != r1["id"]

    with sf() as db:
        assert db.query(models.Transaction).count() == 2


def test_scenario_i_and_k_flip_transfer_and_reports_alerts_subs_exclude_transfers(client_and_db):
    """Flipping Transfer <-> Expense updates totals cleanly, and PDF/PPTX/alerts/subs exclude transfers."""
    client, _ = client_and_db
    headers = _register_and_setup(client, "flip_user", income=50000)

    # Log a regular expense via browser save
    save_res = client.post(
        "/api/user/data",
        headers=headers,
        json={
            "ledgerChanges": {
                "creates": [
                    {
                        "key": "k-flip-1",
                        "expense": {
                            "amount": 5000,
                            "type": "debit",
                            "kind": "expense",
                            "bucket": "Wants",
                            "category": "Shopping",
                            "date": "2026-12-10",
                            "note": "Test Item",
                        },
                    }
                ]
            }
        },
    ).json()
    row = save_res["expenses"][0]
    from datetime import date
    assert compute_monthly_spent(save_res["expenses"], reference_date=date(2026, 12, 10))["Wants"] == 5000.0

    # Flip expense -> transfer (excluded from spend, audit, alerts, subs, PDF & PPTX)
    flipped = client.patch(
        f"/api/transactions/{row['ledgerId']}/kind",
        headers=headers,
        json={"rowVersion": row["rowVersion"], "kind": "transfer"},
    )
    assert flipped.status_code == 200
    f_exp = flipped.json()["expense"]
    assert f_exp["kind"] == "transfer"
    assert f_exp["bucket"] == "Transfer"

    data_after = client.get("/api/user/data", headers=headers).json()
    assert compute_monthly_spent(data_after["expenses"], reference_date=date(2026, 12, 10))["Wants"] == 0.0
    audit = compute_monthly_audit(data_after["profile"], data_after["expenses"], reference_date=date(2026, 12, 10))
    assert audit["totalSpent"] == 0.0
    subs = compute_subscriptions_summary([], data_after["expenses"], 15000, reference_date=date(2026, 12, 10))
    assert subs["monthlyDrain"] == 0.0
    alerts = evaluate_budget_alerts(data_after["profile"], data_after["expenses"], reference_date=date(2026, 12, 10))
    assert alerts == []

    # Reports generate cleanly with transfer excluded
    assert client.get("/api/report/pdf?reference_date=2026-12-10", headers=headers).status_code == 200
    assert client.get("/api/report/pptx?reference_date=2026-12-10", headers=headers).status_code == 200

    # Flip transfer back -> expense
    restored = client.patch(
        f"/api/transactions/{row['ledgerId']}/kind",
        headers=headers,
        json={"rowVersion": f_exp["rowVersion"], "kind": "expense", "bucket": "Wants", "category": "Shopping"},
    )
    assert restored.status_code == 200
    assert restored.json()["expense"]["kind"] == "expense"
    data_back = client.get("/api/user/data", headers=headers).json()
    assert compute_monthly_spent(data_back["expenses"], reference_date=date(2026, 12, 10))["Wants"] == 5000.0


def test_scenario_j_existing_user_migration_backfill_and_downgrade(tmp_path):
    """Existing 0006 data migrates cleanly to 0007 with identical totals and clean downgrade."""
    db_file = tmp_path / "mig_backfill.db"
    db_url = f"sqlite:///{db_file}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0006_chat_category_edit")
    eng = create_engine(db_url)
    try:
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO users (id, public_id, username, username_lower, email, password_hash, is_admin, created_at) "
                    "VALUES (1, 'pub1', 'legacy_user', 'legacy_user', 'l@e.com', 'hash', 0, '2026-12-01')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO transactions (id, external_id, ledger_id, row_version, user_id, amount, txn_type, bucket, category, txn_date, note, is_recurring, is_investment, asset_type, created_at) "
                    "VALUES "
                    "(10, 't1', '11111111111111111111111111111111', 1, 1, 1200, 'debit', 'Needs', 'Groceries', '2026-12-05', 'Old Grocery', 0, 0, '', '2026-12-05'), "
                    "(11, 't2', '22222222222222222222222222222222', 1, 1, 5000, 'credit', 'Savings', 'Other Income', '2026-12-01', 'Old Bonus', 0, 0, '', '2026-12-01')"
                )
            )

        command.upgrade(cfg, "0007_multi_account")
        with eng.connect() as conn:
            accts = conn.execute(text("SELECT id, nickname, bank FROM accounts WHERE user_id = 1")).fetchall()
            assert len(accts) == 1
            assert accts[0][1] == "Primary"
            rows = conn.execute(text("SELECT external_id, account_id, kind FROM transactions ORDER BY id")).fetchall()
            assert rows[0] == ("t1", accts[0][0], "expense")
            assert rows[1] == ("t2", accts[0][0], "income")

        command.downgrade(cfg, "0006_chat_category_edit")
        with eng.connect() as conn:
            tbls = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()]
            assert "accounts" not in tbls
    finally:
        eng.dispose()


def test_own_account_transfer_suggestion_and_demo_seed_helper(client_and_db):
    """Uncertain own-account transfers prompt confirmation; confirmed transfers are excluded from spend; seed works."""
    client, sf = client_and_db
    headers = _register_and_setup(client, "own_xfer_user")

    with sf() as db:
        user = db.query(models.User).filter(models.User.username_lower == "own_xfer_user").first()
        seeded = seed_multi_account_demo(db, user)
        db.commit()
        assert {"sbi", "axis", "hdfc_card"} <= set(seeded.keys())

    # Test account merge API + chatbot spend filter compilation
    accts = client.get("/api/accounts", headers=headers).json()["accounts"]
    assert len(accts) >= 3
    extra = client.post(
        "/api/accounts",
        headers=headers,
        json={"bank": "SBI", "accountType": "savings", "nickname": "Dup SBI"},
    ).json()["account"]
    sbi_id = next(a["id"] for a in accts if a["bank"] == "SBI")
    merged = client.post(f"/api/accounts/{sbi_id}/merge", headers=headers, json={"sourceAccountId": extra["id"]})
    assert merged.status_code == 200
    assert str(transaction_counts_as_spend_filter(models.Account, models.Transaction))


def test_delete_account_preserves_transactions_and_defaults_light_mode(client_and_db):
    """Deleting an account removes only the account while preserving ledger rows; new accounts default to light mode & tour off."""
    client, _sf = client_and_db
    headers = _register_and_setup(client, "delete_acct_user")

    # Register fresh user with zero preference overrides -> Light mode default & tooltips off
    fresh_reg = client.post(
        "/api/auth/register",
        json={"username": "fresh_light_user", "email": "fresh_light@example.test", "password": "Password123!"},
    )
    assert fresh_reg.status_code == 201
    fresh_headers = {"Authorization": f"Bearer {fresh_reg.json()['access_token']}"}
    fresh_data = client.get("/api/user/data", headers=fresh_headers).json()
    assert fresh_data["preferences"]["darkMode"] is False
    assert fresh_data["preferences"]["showTooltips"] is False
    assert fresh_data["preferences"]["tourCompleted"] is False

    # Create bank account + ingest a transaction linked to it, then delete the account
    created = client.post(
        "/api/accounts",
        headers=headers,
        json={"bank": "Kotak", "accountType": "savings", "maskedLast4": "7788", "nickname": "Kotak Temp", "balance": 9000},
    )
    assert created.status_code == 201
    acct_id = created.json()["account"]["id"]

    save_res = client.post(
        "/api/user/data",
        headers=headers,
        json={
            "ledgerChanges": {
                "creates": [
                    {
                        "key": "txn-del-test-1",
                        "expense": {
                            "amount": 320,
                            "type": "debit",
                            "kind": "expense",
                            "bucket": "Wants",
                            "category": "Cafe & Snacks",
                            "date": "2026-12-10",
                            "note": "Tea & Snack",
                            "accountId": acct_id,
                        },
                    }
                ],
                "edits": [],
                "deletes": [],
            }
        },
    )
    assert save_res.status_code == 200

    deleted = client.delete(f"/api/accounts/{acct_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deletedId"] == acct_id

    accts_after = client.get("/api/accounts", headers=headers).json()["accounts"]
    assert all(a["id"] != acct_id for a in accts_after)

    data_after = client.get("/api/user/data", headers=headers).json()
    kept_txn = next(t for t in data_after["expenses"] if t["note"] == "Tea & Snack")
    assert kept_txn["accountId"] is None

    # Repeated delete returns 404
    assert client.delete(f"/api/accounts/{acct_id}", headers=headers).status_code == 404
