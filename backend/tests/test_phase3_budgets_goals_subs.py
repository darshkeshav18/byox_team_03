"""Phase 3 tests: 50/30/20 math, shared fixtures, asset-type validation, and Budgets/Goals/Subscriptions APIs."""

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.tests.ledger_fixtures import seed_user_data
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.services.budget_503020 import (
    compute_dashboard_summary,
    compute_goal_progress,
    compute_investment_summary,
    compute_monthly_audit,
    effective_income,
    normalize_splits,
)
from backend.services.constants import INVESTMENT_ASSET_TYPES
from backend.services.subscriptions import compute_subscriptions_summary

FIXTURES_PATH = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "budget_math_fixtures.json"
SHARED_FIXTURES = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))


@pytest.fixture()
def client(tmp_path):
    """Provide an isolated SQLite DB and FastAPI TestClient per test."""
    db_file = tmp_path / "test_phase3.db"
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
        yield tc
    app.dependency_overrides.clear()
    test_engine.dispose()


def _auth_headers(client: TestClient, username: str = "phase3_user") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "Password123!"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_shared_slider_normalization_fixtures():
    """Python normalize_splits matches every shared slider fixture."""
    for case in SHARED_FIXTURES["slider_normalization_cases"]:
        actual = normalize_splits(
            case["needs"],
            case["wants"],
            case["savings"],
            active_slider=case["active_slider"],
        )
        assert actual == case["expected"], case["name"]
        assert actual["needs"] + actual["wants"] + actual["savings"] == 100


def test_shared_unified_income_sample_case():
    """Verify unified effective_income (₹80k base + ₹10k credits = ₹90k) across all services."""
    case = SHARED_FIXTURES["unified_income_sample_case"]
    ref = date.fromisoformat(case["reference_date"])
    profile = case["profile"]
    expenses = case["expenses"]
    exp = case["expected"]

    assert effective_income(profile["income"], expenses, reference_date=ref) == exp["effectiveIncome"]

    dash = compute_dashboard_summary(profile, expenses, reference_date=ref)
    assert dash["effectiveIncome"] == exp["effectiveIncome"]
    assert dash["baseIncome"] == exp["baseIncome"]
    assert dash["monthlyCredits"] == exp["monthlyCredits"]
    assert dash["totalSpent"] == exp["totalSpent"]
    assert dash["totalSaved"] == exp["totalSaved"]
    assert dash["remaining"] == exp["remaining"]
    for b_name, b_exp in exp["buckets"].items():
        for key, val in b_exp.items():
            assert dash["buckets"][b_name][key] == val

    audit = compute_monthly_audit(profile, expenses, reference_date=ref)
    assert audit["effectiveIncome"] == exp["effectiveIncome"]
    assert audit["score"] == exp["auditScore"]
    assert audit["status"] == exp["auditStatus"]

    inv = compute_investment_summary(profile, expenses, reference_date=ref)
    assert inv["investedPercent"] == exp["investedPercent"]
    assert inv["projected5Yr"] == exp["projected5Yr"]


def test_shared_goal_progress_and_non_compliant_audit_and_subscriptions():
    """Verify goal progress, non-compliant audit, and subscription merge against shared fixtures."""
    for gcase in SHARED_FIXTURES["goal_progress_cases"]:
        ref = date.fromisoformat(gcase["reference_date"])
        res = compute_goal_progress(
            gcase["goal"],
            effective_inc=gcase["effective_income"],
            savings_split=gcase["savings_split"],
            expenses=gcase["expenses"],
            reference_date=ref,
        )
        for key, val in gcase["expected"].items():
            assert res[key] == val

    nc = SHARED_FIXTURES["audit_non_compliant_case"]
    audit = compute_monthly_audit(nc["profile"], nc["expenses"], reference_date=date.fromisoformat(nc["reference_date"]))
    assert audit["effectiveIncome"] == nc["expected"]["effectiveIncome"]
    assert audit["score"] == nc["expected"]["score"]
    assert audit["status"] == nc["expected"]["status"]

    sc = SHARED_FIXTURES["subscription_merge_case"]
    subs = compute_subscriptions_summary(
        sc["subscriptions"],
        sc["expenses"],
        wants_budget=sc["wants_budget"],
        reference_date=date.fromisoformat(sc["reference_date"]),
    )
    assert len(subs["subscriptions"]) == sc["expected"]["count"]
    assert subs["monthlyDrain"] == sc["expected"]["monthlyDrain"]
    assert subs["forgottenCount"] == sc["expected"]["forgottenCount"]
    assert subs["nextRenewal"]["name"] == sc["expected"]["nextRenewalName"]
    assert subs["nextRenewal"]["daysLeft"] == sc["expected"]["nextRenewalDaysLeft"]


def test_meta_constants_and_unknown_asset_type_rejected(client: TestClient):
    """Canonical asset types are exposed via /api/meta/constants and invalid values return 422."""
    meta = client.get("/api/meta/constants")
    assert meta.status_code == 200
    assert meta.json()["assetTypes"] == INVESTMENT_ASSET_TYPES

    headers = _auth_headers(client, "asset_tester")
    bad_res = seed_user_data(client,
        "/api/user/data",
        json={
            "expenses": [
                {
                    "amount": 5000,
                    "bucket": "Savings",
                    "category": "Others",
                    "date": "2026-12-01",
                    "note": "Invalid Type Holding",
                    "isInvestment": True,
                    "assetType": "UnicornCoins",
                }
            ]
        },
        headers=headers,
    )
    assert bad_res.status_code == 422

    # Valid new canonical types (e.g. PPF / EPF, Real Estate, Fixed Deposits) succeed
    ok_res = seed_user_data(client,
        "/api/user/data",
        json={
            "expenses": [
                {
                    "amount": 5000,
                    "bucket": "Savings",
                    "category": "PPF",
                    "date": "2026-12-01",
                    "note": "Annual PPF",
                    "isInvestment": True,
                    "assetType": "PPF / EPF",
                }
            ]
        },
        headers=headers,
    )
    assert ok_res.status_code == 200


def test_budgets_router_endpoints(client: TestClient):
    """Budgets summary, split update, and normalize endpoints behave accurately."""
    headers = _auth_headers(client, "budget_user")
    case = SHARED_FIXTURES["unified_income_sample_case"]

    sync_res = seed_user_data(client,
        "/api/user/data",
        json={"profile": case["profile"], "expenses": case["expenses"]},
        headers=headers,
    )
    assert sync_res.status_code == 200

    summary = client.get(f"/api/budgets/summary?reference_date={case['reference_date']}", headers=headers)
    assert summary.status_code == 200
    body = summary.json()
    assert body["dashboard"]["effectiveIncome"] == 90000.0
    assert body["audit"]["score"] == 98
    assert body["investments"]["projected5Yr"] == 1348849

    norm = client.post(
        "/api/budgets/splits/normalize",
        json={"needs": 60, "wants": 30, "savings": 20, "active_slider": "needs"},
    )
    assert norm.status_code == 200
    assert norm.json() == {"needs": 60, "wants": 24, "savings": 16}

    upd = client.put(
        "/api/budgets/splits",
        json={"income": 100000, "budgetSplits": {"needs": 60, "wants": 24, "savings": 16}},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["income"] == 100000.0


def test_goals_crud_overflow_and_contribution(client: TestClient):
    """Goals router supports CRUD, enforces 100% cap, syncs renames, and logs contributions."""
    headers = _auth_headers(client, "goals_user")
    client.put(
        "/api/budgets/splits",
        json={"income": 100000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
        headers=headers,
    )

    g1 = client.post(
        "/api/goals",
        json={"name": "Emergency Fund", "target": 200000, "linkedSplitPercent": 70},
        headers=headers,
    )
    assert g1.status_code == 201
    goal_id = g1.json()["goal"]["id"]

    overflow = client.post(
        "/api/goals",
        json={"name": "Car", "target": 500000, "linkedSplitPercent": 40},
        headers=headers,
    )
    assert overflow.status_code == 400
    assert overflow.json() == {"error": "Capacity overflow. Remaining: 30%"}

    contrib = client.post(f"/api/goals/{goal_id}/contribute", json={"amount": 10000}, headers=headers)
    assert contrib.status_code == 201
    # Monthly savings rate = 20000 * 0.70 = 14000 (1 active month) + 10000 injection = 24000
    assert contrib.json()["goal"]["accumulated"] == 24000.0

    upd = client.put(
        f"/api/goals/{goal_id}",
        json={"name": "Core Reserve", "target": 200000, "linkedSplitPercent": 70},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["goal"]["accumulated"] == 24000.0

    # Verify Goal Injection note was renamed in user expenses
    data = client.get("/api/user/data", headers=headers).json()
    assert data["expenses"][0]["note"] == "Goal Injection: Core Reserve"

    listed = client.get("/api/goals", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()["goals"]) == 1

    deleted = client.delete(f"/api/goals/{goal_id}", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/goals", headers=headers).json()["goals"] == []


def test_subscriptions_crud_and_sync_and_mark_used(client: TestClient):
    """Subscriptions router creates/updates linked recurring expenses and marks lastUsedDate."""
    headers = _auth_headers(client, "subs_user")
    client.put(
        "/api/budgets/splits",
        json={"income": 100000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
        headers=headers,
    )

    created = client.post(
        "/api/subscriptions",
        json={"name": "Netflix", "cost": 649, "billingDate": 15, "lastUsedDate": "2026-10-01"},
        headers=headers,
    )
    assert created.status_code == 201
    sub_id = created.json()["subscription"]["id"]

    # Linked Wants / OTT expense created automatically
    data = client.get("/api/user/data", headers=headers).json()
    assert len(data["expenses"]) == 1
    assert data["expenses"][0]["note"] == "Subscription: Netflix"
    assert data["expenses"][0]["isRecurring"] is True

    # Forgotten detection on 2026-12-10 (>30 days since 2026-10-01)
    listed = client.get("/api/subscriptions?reference_date=2026-12-10", headers=headers).json()
    assert listed["forgottenCount"] == 1
    assert listed["monthlyDrain"] == 649.0

    # Update subscription syncs linked expense
    upd = client.put(
        f"/api/subscriptions/{sub_id}",
        json={"name": "Netflix 4K", "cost": 799, "billingDate": 20, "lastUsedDate": "2026-10-01"},
        headers=headers,
    )
    assert upd.status_code == 200
    data_after = client.get("/api/user/data", headers=headers).json()
    assert data_after["expenses"][0]["amount"] == 799.0
    assert data_after["expenses"][0]["note"] == "Subscription: Netflix 4K"

    # Mark used updates lastUsedDate
    used = client.post(f"/api/subscriptions/{sub_id}/mark-used?today_date=2026-12-10", headers=headers)
    assert used.status_code == 200
    listed2 = client.get("/api/subscriptions?reference_date=2026-12-10", headers=headers).json()
    assert listed2["forgottenCount"] == 0

    deleted = client.delete(f"/api/subscriptions/{sub_id}", headers=headers)
    assert deleted.status_code == 200
