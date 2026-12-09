"""End-to-end tests for gated production demo mode, seeding, ingest simulation, and CSV verification."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.database import Base, Settings, create_db_engine, get_db, init_db
from backend.demo_seed import (
    DEMO_CAPTURE_PRESETS,
    generate_demo_statement_csv,
    ist_today,
    reset_and_seed_demo_account,
)
from backend.main import app
from backend.models import MerchantPreference, SavingsGoal, Subscription, Transaction, User
from backend.security import hash_password


def _make_settings(**overrides) -> Settings:
    defaults = {
        "app_env": "test",
        "database_url": "sqlite:///./ignored.db",
        "jwt_secret_key": "test-jwt-secret-key-for-demo-production-tests",
        "demo_mode_enabled": True,
        "demo_allowed_usernames": "demo_presenter",
    }
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture()
def demo_env(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'demo_test.db'}"
    engine = create_db_engine(db_url)
    Base.metadata.drop_all(bind=engine)
    init_db(target_engine=engine)
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = SessionTesting()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, SessionTesting
    app.dependency_overrides.clear()
    engine.dispose()


def _register_and_headers(client: TestClient, username: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.invalid", "password": "Password123!"},
    )
    assert res.status_code in (200, 201), res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_demo_gating_blocks_guests_non_demo_and_disabled_mode(demo_env):
    client, _SessionTesting = demo_env
    demo_headers = _register_and_headers(client, "demo_presenter")
    regular_headers = _register_and_headers(client, "regular_user")

    # 1. Unauthenticated guests cannot reach demo endpoints
    assert client.get("/api/demo/presets").status_code == 401
    assert client.get("/api/demo/statement-sample").status_code == 401
    assert client.post("/api/demo/reset").status_code == 401

    # 2. Default DEMO_MODE_ENABLED=false blocks everyone including allowlisted username
    disabled_cfg = _make_settings(demo_mode_enabled=False, demo_allowed_usernames="demo_presenter")
    with (
        patch("backend.routers.user_data.get_settings", return_value=disabled_cfg),
        patch("backend.routers.demo.get_settings", return_value=disabled_cfg),
    ):
        assert client.get("/api/user/data", headers=demo_headers).json()["demoMode"] is False
        assert client.get("/api/demo/presets", headers=demo_headers).status_code == 403
        assert client.get("/api/demo/statement-sample", headers=demo_headers).status_code == 403
        assert client.post("/api/demo/reset", headers=demo_headers).status_code == 403

    # 3. DEMO_MODE_ENABLED=true still blocks regular_user while allowing demo_presenter
    enabled_cfg = _make_settings(demo_mode_enabled=True, demo_allowed_usernames="demo_presenter")
    with (
        patch("backend.routers.user_data.get_settings", return_value=enabled_cfg),
        patch("backend.routers.demo.get_settings", return_value=enabled_cfg),
    ):
        assert client.get("/api/user/data", headers=regular_headers).json()["demoMode"] is False
        assert client.get("/api/demo/presets", headers=regular_headers).status_code == 403
        assert client.get("/api/demo/statement-sample", headers=regular_headers).status_code == 403
        assert client.post("/api/demo/reset", headers=regular_headers).status_code == 403

        assert client.get("/api/user/data", headers=demo_headers).json()["demoMode"] is True
        presets_res = client.get("/api/demo/presets", headers=demo_headers)
        assert presets_res.status_code == 200
        assert len(presets_res.json()["presets"]) == len(DEMO_CAPTURE_PRESETS)


def test_seeder_is_idempotent_and_reset_isolated_to_demo_user(demo_env):
    client, SessionTesting = demo_env
    other_headers = _register_and_headers(client, "real_student")
    client.post(
        "/api/ingest",
        headers=other_headers,
        json={
            "raw_text": "Rs.99.00 debited from A/c **1111 To Swiggy On 05/12/26 UPI Ref No 999888777666",
            "source_type": "sms",
            "sender_or_package": "VK-HDFCBK",
            "timestamp": 1796470000000,
            "capture_id": "real-student-cap-1",
        },
    )

    with SessionTesting() as db:
        demo_user = User(
            public_id="demo-uid-1",
            username="demo_presenter",
            username_lower="demo_presenter",
            email="demo@example.invalid",
            password_hash=hash_password("Password123!"),
            is_admin=True,
        )
        db.add(demo_user)
        db.commit()
        db.refresh(demo_user)

        first = reset_and_seed_demo_account(db, demo_user, reset=False)
        assert first["transactions"] > 10
        assert first["subscriptions"] == 2
        assert first["goals"] == 1

        # Running a second time without reset adds 0 duplicate rows
        second = reset_and_seed_demo_account(db, demo_user, reset=False)
        assert second == {"transactions": 0, "subscriptions": 0, "goals": 0}

        # Add an extra transaction on demo_user, then reset=True wipes and restores exact starter count
        db.add(
            Transaction(
                external_id="extra-row",
                user_id=demo_user.id,
                amount=123.0,
                txn_type="debit",
                bucket="Wants",
                category="Shopping",
                txn_date=ist_today().isoformat(),
                note="Temporary Row",
            )
        )
        db.commit()

        after_reset = reset_and_seed_demo_account(db, demo_user, reset=True)
        assert after_reset["transactions"] == first["transactions"]
        assert db.query(Transaction).filter(Transaction.user_id == demo_user.id).count() == first["transactions"]
        assert db.query(MerchantPreference).filter(MerchantPreference.user_id == demo_user.id).count() == 1
        assert db.query(Subscription).filter(Subscription.user_id == demo_user.id).count() == 2
        assert db.query(SavingsGoal).filter(SavingsGoal.user_id == demo_user.id).count() == 1

    # Verify unrelated user row survived intact
    other_data = client.get("/api/user/data", headers=other_headers).json()
    assert len(other_data["expenses"]) == 1
    assert other_data["expenses"][0]["note"] == "Swiggy"


def test_simulated_capture_categorization_memory_and_statement_flow(demo_env):
    client, SessionTesting = demo_env
    demo_headers = _register_and_headers(client, "demo_presenter")
    enabled_cfg = _make_settings(demo_mode_enabled=True, demo_allowed_usernames="demo_presenter")

    with (
        patch("backend.routers.user_data.get_settings", return_value=enabled_cfg),
        patch("backend.routers.demo.get_settings", return_value=enabled_cfg),
    ):
        # Seed clean starter state via gated /api/demo/reset
        reset_res = client.post("/api/demo/reset", headers=demo_headers)
        assert reset_res.status_code == 200

        presets = {p["id"]: p for p in client.get("/api/demo/presets", headers=demo_headers).json()["presets"]}

        # 1. Swiggy SMS through real /api/ingest auto-files as Wants / Food Delivery
        p_swiggy = presets["hdfc-swiggy-auto"]
        ing1 = client.post(
            "/api/ingest",
            headers=demo_headers,
            json={
                "raw_text": p_swiggy["raw_text"],
                "source_type": p_swiggy["source_type"],
                "sender_or_package": p_swiggy["sender_or_package"],
                "timestamp": 1796550000000,
                "capture_id": "sim-swiggy-1",
            },
        )
        assert ing1.status_code == 200
        assert ing1.json()["action"] == "auto_filed"
        assert (ing1.json()["bucket"], ing1.json()["category"]) == ("Wants", "Food Delivery")

        # 2. SuperMoney BLINKITCOMMERCE stays Uncategorized and yields a Groceries suggestion (0.75)
        p_blinkit = presets["supermoney-blinkit-suggested"]
        ing2 = client.post(
            "/api/ingest",
            headers=demo_headers,
            json={
                "raw_text": p_blinkit["raw_text"],
                "source_type": p_blinkit["source_type"],
                "sender_or_package": p_blinkit["sender_or_package"],
                "timestamp": 1796550010000,
                "capture_id": "sim-blinkit-1",
            },
        )
        assert ing2.status_code == 200
        assert ing2.json()["action"] == "needs_categorization"

        cat_info = client.get("/api/categorization/suggestions", headers=demo_headers).json()
        blinkit_sugg = [s for s in cat_info["suggestions"] if s["category"] == "Groceries" and s["source"] == "rule"]
        assert len(blinkit_sugg) >= 1
        assert blinkit_sugg[0]["confidence"] == 0.75

        # 3. Unknown Campus Cafe (SBI Refno) -> edit & remember -> repeat Campus Cafe (new Refno) auto-files!
        p_camp_unknown = presets["sbi-unknown-campus-cafe"]
        ing3 = client.post(
            "/api/ingest",
            headers=demo_headers,
            json={
                "raw_text": p_camp_unknown["raw_text"],
                "source_type": p_camp_unknown["source_type"],
                "sender_or_package": p_camp_unknown["sender_or_package"],
                "timestamp": 1796550020000,
                "capture_id": "sim-campus-1",
            },
        )
        assert ing3.json()["action"] == "needs_categorization"

        ledger_before = client.get("/api/user/data", headers=demo_headers).json()
        target_row = next(r for r in ledger_before["expenses"] if r["note"].startswith("Campus Cafe Refno") and r["amount"] == 245.0)

        save_res = client.post(
            "/api/user/data",
            headers=demo_headers,
            json={
                "profile": ledger_before["profile"],
                "subscriptions": ledger_before["subscriptions"],
                "goals": ledger_before["goals"],
                "preferences": ledger_before["preferences"],
                "ledgerChanges": {
                    "creates": [],
                    "deletes": [],
                    "edits": [
                        {
                            "ledgerId": target_row["ledgerId"],
                            "rowVersion": target_row["rowVersion"],
                            "expense": {**target_row, "bucket": "Wants", "category": "Dining Out"},
                        }
                    ],
                },
            },
        )
        assert save_res.status_code == 200

        rem_res = client.post(
            "/api/categorization/remember",
            headers=demo_headers,
            json={"ledgerId": target_row["ledgerId"], "bucket": "Wants", "category": "Dining Out"},
        )
        assert rem_res.status_code == 200
        assert rem_res.json()["merchant"] == "campus cafe"

        # Now repeat Campus Cafe with a DIFFERENT Refno -> auto_filed via memory!
        p_camp_repeat = presets["sbi-repeat-campus-cafe"]
        ing4 = client.post(
            "/api/ingest",
            headers=demo_headers,
            json={
                "raw_text": p_camp_repeat["raw_text"],
                "source_type": p_camp_repeat["source_type"],
                "sender_or_package": p_camp_repeat["sender_or_package"],
                "timestamp": 1796550030000,
                "capture_id": "sim-campus-repeat-1",
            },
        )
        assert ing4.status_code == 200
        assert ing4.json()["action"] == "auto_filed"
        assert (ing4.json()["bucket"], ing4.json()["category"]) == ("Wants", "Dining Out")

        # 4. Statement CSV Preview & Apply flow (matches, 1d gap, deliberate mismatch, statement-only)
        sample = client.get("/api/demo/statement-sample", headers=demo_headers).json()
        prev_res = client.post(
            "/api/statements/preview",
            headers=demo_headers,
            json={"filename": sample["filename"], "csvText": sample["csvText"]},
        )
        assert prev_res.status_code == 200
        preview = prev_res.json()
        assert len(preview["matched"]) >= 3
        assert len(preview["different"]) == 1
        assert preview["different"][0]["ledgerEntry"]["note"] == "BESCOM Power"
        assert preview["different"][0]["differences"] == ["amount"]
        assert preview["different"][0]["statementRow"]["amount"] == 1485.0
        assert len(preview["statementOnly"]) == 1
        assert "METRO" in preview["statementOnly"][0]["description"]
        assert any(r["note"] == "Local Fruit Market (Cash)" for r in preview["ledgerOnly"])

        # Preview over 1 MB fails cleanly with 413
        oversized = client.post(
            "/api/statements/preview",
            headers=demo_headers,
            json={"filename": "huge.csv", "csvText": "Txn Date,Description,Amount\n" + ("01/12/2026,X,10\n" * 90000)},
        )
        assert oversized.status_code == 413

        # Stale rowVersion on apply returns 409
        bescom_diff = preview["different"][0]
        stale_apply = client.post(
            "/api/statements/apply",
            headers=demo_headers,
            json={
                "verified": [],
                "corrections": [
                    {
                        "ledgerId": bescom_diff["ledgerEntry"]["ledgerId"],
                        "rowVersion": bescom_diff["ledgerEntry"]["rowVersion"] + 99,
                        "amount": 1485.0,
                    }
                ],
                "additions": [],
            },
        )
        assert stale_apply.status_code == 409

        # Approved apply updates BESCOM Power, marks Verified/Corrected, and adds Metro Topup idempotently
        stmt_only = preview["statementOnly"][0]
        apply_res = client.post(
            "/api/statements/apply",
            headers=demo_headers,
            json={
                "verified": [
                    {"ledgerId": m["ledgerEntry"]["ledgerId"], "rowVersion": m["ledgerEntry"]["rowVersion"]}
                    for m in preview["matched"]
                ],
                "corrections": [
                    {
                        "ledgerId": bescom_diff["ledgerEntry"]["ledgerId"],
                        "rowVersion": bescom_diff["ledgerEntry"]["rowVersion"],
                        "amount": bescom_diff["statementRow"]["amount"],
                    }
                ],
                "additions": [
                    {
                        "rowId": stmt_only["rowId"],
                        "createKey": "demo-stmt-add-metro",
                        "amount": stmt_only["amount"],
                        "date": stmt_only["date"],
                        "direction": stmt_only["direction"],
                        "description": stmt_only["description"],
                    }
                ],
            },
        )
        assert apply_res.status_code == 200
        applied = apply_res.json()
        assert applied["correctedCount"] == 1
        assert applied["addedCount"] == 1
        assert applied["verifiedCount"] == len(preview["matched"])

        updated_bescom = next(r for r in applied["expenses"] if r["ledgerId"] == bescom_diff["ledgerEntry"]["ledgerId"])
        assert updated_bescom["amount"] == 1485.0
        assert updated_bescom["rowVersion"] == bescom_diff["ledgerEntry"]["rowVersion"] + 1
        status_map = {s["ledgerId"]: s for s in applied["appliedStatuses"]}
        assert status_map[updated_bescom["ledgerId"]]["status"] == "Corrected"
        assert status_map[updated_bescom["ledgerId"]]["rowVersion"] == updated_bescom["rowVersion"]


def test_fixtures_and_demo_presets_contain_no_secrets_or_real_data():
    root = Path(__file__).resolve().parents[2]
    candidates = [
        root / "shared" / "fixtures" / "statements" / "demo_statement.csv",
        root / "shared" / "fixtures" / "categorizer_fixtures.json",
        root / "backend" / "demo_seed.py",
    ]
    secret_re = re.compile(r"(?:sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,}|postgres(?:ql)?://[^:]+:[^@]+@)")
    for path in candidates:
        content = path.read_text(encoding="utf-8")
        assert not secret_re.search(content), f"Secret-like token found in {path}"
    csv_sample = generate_demo_statement_csv()
    assert "DEMO" in csv_sample and not secret_re.search(csv_sample)
    presets_json = json.dumps(DEMO_CAPTURE_PRESETS)
    assert not secret_re.search(presets_json)
