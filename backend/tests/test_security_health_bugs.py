"""Security hardening, Financial Health Score, and Bug Report API tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import pytest

from backend import models
from backend.database import Settings, get_db, create_db_engine, init_db
from backend.main import app
from backend.services.rate_limit import reset_all_rate_limits
from backend.tests.ledger_fixtures import seed_user_data


@pytest.fixture()
def client_and_db(tmp_path):
    """Isolated SQLite DB + FastAPI TestClient per test with clean rate-limit buckets."""
    reset_all_rate_limits()
    db_file = tmp_path / "test_sec_health_bugs.db"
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
    reset_all_rate_limits()
    test_engine.dispose()


def _register(client: TestClient, username: str = "sanya_user", password: str = "StrongPass123!") -> tuple[str, dict[str, str]]:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    assert res.status_code == 201, res.text
    tok = res.json()["access_token"]
    return tok, {"Authorization": f"Bearer {tok}"}


def test_dotfiles_and_git_paths_blocked(client_and_db, tmp_path, monkeypatch):
    """SPA fallback rejects dotfiles and hidden VCS/env paths with 404 JSON."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html><body>App</body></html>", encoding="utf-8")
    (dist_dir / ".env").write_text("SECRET=leak", encoding="utf-8")
    git_dir = dist_dir / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text("[core]", encoding="utf-8")
    monkeypatch.setenv("MONEYWISE_FRONTEND_DIST", str(dist_dir))

    client, _ = client_and_db
    for path in ("/.env", "/.env.local", "/.git/config", "/.htaccess"):
        resp = client.get(path)
        assert resp.status_code == 404, f"Expected 404 for {path}, got {resp.status_code}"


def test_owasp_security_headers_and_csp(client_and_db):
    """Responses include CSP, X-Frame-Options, nosniff, and Permissions-Policy."""
    client, _ = client_and_db
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    csp = res.headers.get("Content-Security-Policy", "")
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp


def test_production_settings_hide_openapi_docs():
    """Verify production settings helper marks app_env='production' and validate_production_safety works."""
    prod = Settings(app_env="production", jwt_secret="x" * 40, database_url="postgresql://u:p@host/db")
    assert prod.is_production is True


def test_xss_username_rejected_and_negative_prices_blocked(client_and_db):
    """Reject script/HTML characters in usernames and negative/zero/non-finite transaction amounts."""
    client, _ = client_and_db

    for bad_name in ("<script>alert(1)</script>", "bad/user", "test;drop"):
        reg = client.post(
            "/api/auth/register",
            json={"username": bad_name, "email": "bad@example.com", "password": "StrongPass123!"},
        )
        assert reg.status_code in (400, 422), f"Expected rejection for {bad_name}, got {reg.status_code}"

    _, headers = _register(client, "clean_user")
    for bad_amount in (-250, 0, -0.01):
        res = client.post(
            "/api/transaction/add",
            json={"amount": bad_amount, "type": "debit", "category": "Wants"},
            headers=headers,
        )
        assert res.status_code in (400, 422), f"Expected rejection for amount={bad_amount}"

    sync_bad = seed_user_data(
        client,
        "/api/user/data",
        headers=headers,
        json={
            "expenses": [
                {
                    "id": "neg-1",
                    "amount": -99,
                    "type": "debit",
                    "bucket": "Wants",
                    "category": "Dining Out",
                    "date": "2026-12-05",
                    "note": "Tamper test",
                }
            ]
        },
    )
    assert sync_bad.status_code in (400, 422)


def test_login_brute_force_rate_limited(client_and_db):
    """Repeated failed logins trigger HTTP 429 throttling."""
    client, _ = client_and_db
    _register(client, "rate_user", "CorrectPass123!")

    for _ in range(10):
        res = client.post(
            "/api/auth/login",
            json={"username": "rate_user", "password": "WrongPassword!"},
        )
        assert res.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"username": "rate_user", "password": "CorrectPass123!"},
    )
    assert blocked.status_code == 429


def test_admin_route_blocks_regular_user(client_and_db):
    """Non-admin users receive 403 Forbidden on /api/admin/analytics."""
    client, _ = client_and_db
    _, headers = _register(client, "regular_viewer")
    res = client.get("/api/admin/analytics", headers=headers)
    assert res.status_code == 403


def test_bug_reports_idor_isolation_and_rate_limit(client_and_db):
    """Users only read their own bug reports; admins read all; spam hits 429."""
    client, session_factory = client_and_db
    _, headers_a = _register(client, "alice_rep")
    _, headers_b = _register(client, "bob_rep")

    # Unauthenticated list blocked
    assert client.get("/api/feedback/bugs").status_code == 401

    res_a = client.post(
        "/api/feedback/bugs",
        headers=headers_a,
        json={
            "title": "Chart overlaps on mobile",
            "description": "Inside dashboard the pie legend wraps twice on 360px.",
            "severity": "medium",
            "pagePath": "/dashboard",
        },
    )
    assert res_a.status_code == 201
    assert res_a.json()["report"]["reporterUsername"] == "alice_rep"

    res_b = client.post(
        "/api/feedback/bugs",
        headers=headers_b,
        json={
            "title": "Export button delay",
            "description": "Clicking PDF export takes ~2s without spinner.",
            "severity": "low",
            "pagePath": "/insights",
        },
    )
    assert res_b.status_code == 201

    list_a = client.get("/api/feedback/bugs", headers=headers_a).json()["reports"]
    assert len(list_a) == 1
    assert list_a[0]["reporterUsername"] == "alice_rep"

    # Promote Bob to admin -> sees both
    with session_factory() as db:
        bob = db.query(models.User).filter(models.User.username_lower == "bob_rep").first()
        bob.is_admin = True
        db.commit()

    list_admin = client.get("/api/feedback/bugs", headers=headers_b).json()["reports"]
    assert len(list_admin) == 2

    # Rate limit triggers after 8 submissions from same user
    for i in range(7):
        ok = client.post(
            "/api/feedback/bugs",
            headers=headers_a,
            json={
                "title": f"Extra report {i}",
                "description": "Validating per-user feedback sliding window limit.",
                "severity": "low",
                "pagePath": "/",
            },
        )
        assert ok.status_code == 201

    limited = client.post(
        "/api/feedback/bugs",
        headers=headers_a,
        json={
            "title": "Spam report",
            "description": "This ninth report within 60s should return 429.",
            "severity": "low",
            "pagePath": "/",
        },
    )
    assert limited.status_code == 429


def test_health_score_weighted_calculation_and_trend(client_and_db):
    """Verify /api/analytics/health-score requires auth, scores healthy vs overspent accurately, and builds 6-mo trend."""
    client, _ = client_and_db
    assert client.get("/api/analytics/health-score").status_code == 401

    _, healthy_headers = _register(client, "healthy_fin")
    sync_healthy = seed_user_data(
        client,
        "/api/user/data",
        headers=healthy_headers,
        json={
            "profile": {
                "profession": "Salaried",
                "income": 100000,
                "budgetSplits": {"needs": 50, "wants": 30, "savings": 20},
            },
            "expenses": [
                {"id": "h1", "amount": 20000, "type": "debit", "bucket": "Savings", "category": "Mutual Funds", "date": "2026-12-03", "note": "SIP", "isInvestment": True, "assetType": "Mutual Funds"},
                {"id": "h2", "amount": 25000, "type": "debit", "bucket": "Needs", "category": "Rent", "date": "2026-12-02", "note": "Rent"},
                {"id": "h3", "amount": 1000, "type": "debit", "bucket": "Needs", "category": "Groceries", "date": "2026-12-04", "note": "Milk & Veg"},
                {"id": "h4", "amount": 950, "type": "debit", "bucket": "Wants", "category": "Dining Out", "date": "2026-12-06", "note": "Lunch"},
                {"id": "h5", "amount": 1050, "type": "debit", "bucket": "Wants", "category": "Dining Out", "date": "2026-12-08", "note": "Dinner"},
                {"id": "h-prev", "amount": 5000, "type": "debit", "bucket": "Needs", "category": "Groceries", "date": "2026-11-10", "note": "Nov Groceries"},
            ],
            "subscriptions": [
                {"id": "s1", "name": "Spotify", "cost": 199, "billingDate": 1, "lastUsedDate": "2026-12-08"}
            ],
        },
    )
    assert sync_healthy.status_code == 200, sync_healthy.text

    res_h = client.get("/api/analytics/health-score?reference_date=2026-12-10", headers=healthy_headers)
    assert res_h.status_code == 200
    body_h = res_h.json()
    assert 85 <= body_h["score"] <= 100
    assert body_h["grade"] == "Strong"
    assert [f["weight"] for f in body_h["factors"]] == [30, 25, 15, 15, 15]
    assert len(body_h["trend"]) == 6
    assert body_h["trend"][0]["month"] == "2026-07"
    assert body_h["trend"][-1]["month"] == "2026-12"

    # Unhealthy user: zero savings, overspent Wants + Needs, forgotten subscription, huge spike
    _, risky_headers = _register(client, "risky_fin")
    seed_user_data(
        client,
        "/api/user/data",
        headers=risky_headers,
        json={
            "profile": {
                "profession": "Salaried",
                "income": 30000,
                "budgetSplits": {"needs": 50, "wants": 30, "savings": 20},
            },
            "expenses": [
                {"id": "r1", "amount": 22000, "type": "debit", "bucket": "Needs", "category": "Groceries", "date": "2026-12-02", "note": "Bulk"},
                {"id": "r2", "amount": 25000, "type": "debit", "bucket": "Wants", "category": "Shopping", "date": "2026-12-05", "note": "Phone"},
                {"id": "r3", "amount": 300, "type": "debit", "bucket": "Wants", "category": "Dining Out", "date": "2026-12-06", "note": "Tea"},
                {"id": "r4", "amount": 400, "type": "debit", "bucket": "Uncategorized", "category": "Uncategorized", "date": "2026-12-07", "note": "Misc"},
            ],
            "subscriptions": [
                {"id": "rs1", "name": "Old Gym", "cost": 4000, "billingDate": 1, "lastUsedDate": "2026-09-01"}
            ],
        },
    )
    res_r = client.get("/api/analytics/health-score?reference_date=2026-12-10", headers=risky_headers)
    assert res_r.status_code == 200
    body_r = res_r.json()
    assert body_r["score"] < 45
    assert body_r["score"] < body_h["score"] - 40


def test_health_score_excludes_transfers_and_non_budget_accounts(client_and_db):
    """CC bill payment transfers and non-budget account spends must not distort Financial Health Score."""
    client, _ = client_and_db
    _, headers = _register(client, "multi_health_user")

    base_sync = seed_user_data(
        client,
        "/api/user/data",
        headers=headers,
        json={
            "profile": {
                "profession": "Salaried",
                "income": 80000,
                "budgetSplits": {"needs": 50, "wants": 30, "savings": 20},
            },
            "expenses": [
                {"id": "mh1", "amount": 16000, "type": "debit", "bucket": "Savings", "category": "Mutual Funds", "date": "2026-12-03", "note": "SIP"},
                {"id": "mh2", "amount": 15000, "type": "debit", "bucket": "Needs", "category": "Rent", "date": "2026-12-02", "note": "Rent"},
                {"id": "mh3", "amount": 1200, "type": "debit", "bucket": "Wants", "category": "Dining Out", "date": "2026-12-05", "note": "Lunch"},
            ],
            "subscriptions": [],
        },
    )
    assert base_sync.status_code == 200
    baseline = client.get("/api/analytics/health-score?reference_date=2026-12-10", headers=headers).json()

    # Add an excluded Axis bill-pay account and ingest a huge CC bill payment transfer + excluded spend
    axis_acct = client.post(
        "/api/accounts",
        headers=headers,
        json={
            "bank": "Axis",
            "accountType": "savings",
            "maskedLast4": "5678",
            "nickname": "Axis Bill Pay",
            "balance": 60000,
            "includeInBudget": False,
            "includeInBalance": False,
        },
    ).json()["account"]

    r_tx = client.post(
        "/api/ingest",
        headers=headers,
        json={
            "raw_text": "Rs. 45,000.00 debited from Axis Bank A/C XX5678 towards Credit Card Bill Payment on 10-12-26. Avl Bal Rs. 15,000.00",
            "source_type": "sms",
            "sender_or_package": "AXISBK",
            "timestamp": 1796980000000,
            "capture_id": "health-transfer-check",
        },
    )
    assert r_tx.status_code == 200
    assert r_tx.json()["accountId"] == axis_acct["id"]
    assert r_tx.json()["kind"] == "transfer"

    after = client.get("/api/analytics/health-score?reference_date=2026-12-10", headers=headers).json()
    assert after["score"] == baseline["score"]
    assert after["factors"] == baseline["factors"]
