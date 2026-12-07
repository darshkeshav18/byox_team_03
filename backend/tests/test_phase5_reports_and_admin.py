"""Phase 5 tests: Admin analytics RBAC/CLI, dl_token security, PDF/PPTX reports & robustness."""

from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pypdf import PdfReader
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.tests.ledger_fixtures import seed_user_data
from backend.cli import set_admin_status, sync_admin_usernames
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.security import create_access_token, create_download_token


@pytest.fixture()
def client_and_session(tmp_path):
    """Provide an isolated SQLite DB and FastAPI TestClient per test."""
    db_file = tmp_path / "test_phase5.db"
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


def _register(client: TestClient, username: str, password: str = "Password123!") -> str:
    res = client.post(
        "/api/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": password},
    )
    assert res.status_code == 201
    return res.json()["access_token"]


def test_admin_analytics_rbac_demotion_and_non_admin_aggregation(client_and_session):
    """Covers: no token, regular user, admin, expired token, immediate demotion, and non-admin-only metrics."""
    client, session_factory = client_and_session

    # 1. No token -> 401
    assert client.get("/api/admin/analytics").status_code == 401

    # 2. Register regular users & seed data
    tok_u1 = _register(client, "reg_user1")
    tok_u2 = _register(client, "reg_user2")
    tok_admin = _register(client, "chief_admin")

    seed_user_data(client,
        "/api/user/data",
        json={
            "profile": {"profession": "Salaried", "income": 60000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            "expenses": [
                {"amount": 10000, "bucket": "Needs", "category": "Rent", "date": "2026-12-01", "note": "Rent"},
                {"amount": 5000, "bucket": "Savings", "category": "PPF", "date": "2026-12-02", "note": "PPF"},
            ],
        },
        headers={"Authorization": f"Bearer {tok_u1}"},
    )
    seed_user_data(client,
        "/api/user/data",
        json={
            "profile": {"profession": "Student", "income": 20000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            "expenses": [
                {"amount": 2000, "bucket": "Wants", "category": "Food Delivery", "date": "2026-12-03", "note": "Lunch"},
            ],
        },
        headers={"Authorization": f"Bearer {tok_u2}"},
    )
    # Give admin a huge income/expense that MUST be excluded from averages & distributions
    seed_user_data(client,
        "/api/user/data",
        json={
            "profile": {"profession": "Business Owner", "income": 9000000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            "expenses": [
                {"amount": 500000, "bucket": "Wants", "category": "Luxury", "date": "2026-12-04", "note": "Admin Private"},
            ],
        },
        headers={"Authorization": f"Bearer {tok_admin}"},
    )

    # 3. Regular user token -> 403
    reg_res = client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {tok_u1}"})
    assert reg_res.status_code == 403
    assert reg_res.json() == {"error": "Admin access required"}

    # 4. Registering a username listed in ADMIN_USERNAMES must NOT auto-promote
    with session_factory() as db:
        # Simulate ADMIN_USERNAMES containing "squatter_name", register -> stays non-admin
        tok_squat = _register(client, "squatter_name")
        squat_user = db.query(models.User).filter_by(username_lower="squatter_name").one()
        assert squat_user.is_admin is False

        # Startup sync promotes ONLY existing users listed in ADMIN_USERNAMES (does not create missing ones)
        promoted = sync_admin_usernames(db, ["chief_admin", "nonexistent_ghost"])
        assert promoted == ["chief_admin"]
        assert db.query(models.User).filter_by(username_lower="nonexistent_ghost").first() is None

    # 5. Admin token -> 200; totalUsers includes admins, aggregates exclude admins
    adm_res = client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {tok_admin}"})
    assert adm_res.status_code == 200
    body = adm_res.json()
    assert body["totalUsers"] == 4
    assert body["adminCount"] == 1
    assert body["nonAdminCount"] == 3
    # Non-admin incomes: 60000 + 20000 + 0 = 80000 / 3 = 26667
    assert body["avgIncome"] == 26667
    assert body["totalExpenses"] == 12000.0
    assert body["totalSavings"] == 5000.0
    assert "Business Owner" not in body["professionSplit"]
    assert all(c["category"] != "Luxury" for c in body["topCategories"])

    # 6. Expired admin token -> 401
    expired_adm = create_access_token(subject="chief_admin", public_id="u_adm", expires_delta=timedelta(seconds=-10))
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {expired_adm}"}).status_code == 401

    # 7. Demote admin while holding still-valid JWT -> immediate 403
    with session_factory() as db:
        set_admin_status(db, "chief_admin", is_admin=False)
    demoted_res = client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {tok_admin}"})
    assert demoted_res.status_code == 403
    assert demoted_res.json() == {"error": "Admin access required"}


def test_dl_token_single_purpose_and_auth_guards(client_and_session):
    """Covers: dl_token issuance, single-purpose enforcement, expired/missing/wrong-purpose rejections."""
    client, _ = client_and_session
    login_token = _register(client, "dl_user")

    # Missing auth on /api/report/token and /api/report/pdf|pptx -> 401
    assert client.post("/api/report/token").status_code == 401
    assert client.get("/api/report/pdf").status_code == 401
    assert client.get("/api/report/pptx").status_code == 401

    # Issue 60s dl_token
    tok_res = client.post("/api/report/token", headers={"Authorization": f"Bearer {login_token}"})
    assert tok_res.status_code == 200
    dl_token = tok_res.json()["dl_token"]
    assert tok_res.json()["expires_in"] == 60

    # dl_token MUST be rejected on non-report endpoints
    assert client.get("/api/user/data", headers={"Authorization": f"Bearer {dl_token}"}).status_code == 401
    assert client.get("/api/budgets/summary", headers={"Authorization": f"Bearer {dl_token}"}).status_code == 401
    assert client.post("/api/report/token", headers={"Authorization": f"Bearer {dl_token}"}).status_code == 401

    # Normal login JWT MUST be rejected in ?dl_token=
    wrong_dl = client.get(f"/api/report/pdf?dl_token={login_token}")
    assert wrong_dl.status_code == 401
    assert wrong_dl.json() == {"error": "Invalid token purpose"}

    # Expired dl_token MUST be rejected
    expired_dl = create_download_token(subject="dl_user", public_id="u_dl", expires_delta=timedelta(seconds=-5))
    exp_res = client.get(f"/api/report/pptx?dl_token={expired_dl}")
    assert exp_res.status_code == 401
    assert exp_res.json() == {"error": "Token expired"}

    # Valid dl_token succeeds on PDF and PPTX
    assert client.get(f"/api/report/pdf?dl_token={dl_token}").status_code == 200
    assert client.get(f"/api/report/pptx?dl_token={dl_token}").status_code == 200

    # Valid Bearer login token also succeeds on PDF and PPTX
    assert client.get("/api/report/pdf", headers={"Authorization": f"Bearer {login_token}"}).status_code == 200
    assert client.get("/api/report/pptx", headers={"Authorization": f"Bearer {login_token}"}).status_code == 200


def test_pdf_and_pptx_content_effective_income_and_user_isolation(client_and_session):
    """Validates PDF page count/text and PPTX slide count/tables/text with unified effective_income."""
    client, _ = client_and_session
    tok_a = _register(client, "report_alice")
    tok_b = _register(client, "report_bob")

    # Alice: base 80k + 10k credit = 90k effective_income; Needs 42k, Wants 24k, Savings 16k
    seed_user_data(client,
        "/api/user/data",
        json={
            "profile": {"profession": "Salaried", "income": 80000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            "expenses": [
                {"amount": 10000, "type": "credit", "bucket": "Savings", "category": "Other Income", "date": "2026-12-03", "note": "Freelance Credit"},
                {"amount": 42000, "type": "debit", "bucket": "Needs", "category": "Rent", "date": "2026-12-02", "note": "Apartment Rent"},
                {"amount": 24000, "type": "debit", "bucket": "Wants", "category": "Food Delivery", "date": "2026-12-05", "note": "Swiggy Party"},
                {"amount": 16000, "type": "debit", "bucket": "Savings", "category": "Mutual Funds", "date": "2026-12-06", "note": "Index SIP", "isInvestment": True, "assetType": "Mutual Funds"},
            ],
        },
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    # Bob has separate data (must never leak even if ?username=report_alice is passed)
    seed_user_data(client,
        "/api/user/data",
        json={
            "profile": {"profession": "Student", "income": 15000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            "expenses": [{"amount": 1000, "type": "debit", "bucket": "Needs", "category": "Groceries", "date": "2026-12-01", "note": "Bob Secret Store"}],
        },
        headers={"Authorization": f"Bearer {tok_b}"},
    )

    # Check PDF for Alice
    pdf_res = client.get("/api/report/pdf?reference_date=2026-12-10", headers={"Authorization": f"Bearer {tok_a}"})
    assert pdf_res.status_code == 200
    reader = PdfReader(BytesIO(pdf_res.content))
    assert len(reader.pages) == 2
    p1_text = reader.pages[0].extract_text()
    p2_text = reader.pages[1].extract_text()
    assert "MoneyWise Personal Financial Statement" in p1_text
    assert "REPORT_ALICE" in p1_text
    assert "INR 90,000" in p1_text  # effective_income = 80k + 10k
    assert "Compliance Score: 98/100" in p1_text
    assert "Transaction Ledger (Passbook View)" in p2_text
    assert "Apartment Rent" in p2_text

    # Check PPTX for Alice
    pptx_res = client.get("/api/report/pptx?reference_date=2026-12-10", headers={"Authorization": f"Bearer {tok_a}"})
    assert pptx_res.status_code == 200
    prs = Presentation(BytesIO(pptx_res.content))
    assert len(prs.slides) == 3

    s1_text = "\n".join(s.text for s in prs.slides[0].shapes if s.has_text_frame)
    assert "MONEYWISE WEALTH AUDIT" in s1_text
    assert "REPORT_ALICE" in s1_text

    s2_tables = [s.table for s in prs.slides[1].shapes if s.has_table]
    assert len(s2_tables) == 1
    assert s2_tables[0].cell(0, 0).text == "Budget Split"
    assert "₹45,000 (50%)" in s2_tables[0].cell(1, 1).text  # 50% of 90k effective_income
    s2_text = "\n".join(s.text for s in prs.slides[1].shapes if s.has_text_frame)
    assert "₹90,000" in s2_text

    s3_text = "\n".join(s.text for s in prs.slides[2].shapes if s.has_text_frame)
    assert "Top Expenditures:" in s3_text
    assert "Food Delivery Aggregate: ₹24,000 (1 orders)" in s3_text

    # Bob passing ?username=report_alice STILL only gets Bob's data
    bob_pdf = client.get("/api/report/pdf?username=report_alice&reference_date=2026-12-10", headers={"Authorization": f"Bearer {tok_b}"})
    bob_text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(bob_pdf.content)).pages)
    assert "REPORT_BOB" in bob_text
    assert "Bob Secret Store" in bob_text
    assert "Apartment Rent" not in bob_text


def test_reports_robustness_zero_many_long_names_and_large_indian_numbers(client_and_session):
    """Covers: 0 transactions, 50-transaction pagination, very long merchant names, and Indian digit grouping."""
    client, _ = client_and_session
    tok_empty = _register(client, "empty_user")
    tok_heavy = _register(client, "heavy_user")

    # 1. Zero transactions user
    empty_pdf = PdfReader(BytesIO(client.get("/api/report/pdf?reference_date=2026-12-10", headers={"Authorization": f"Bearer {tok_empty}"}).content))
    assert len(empty_pdf.pages) == 2
    empty_pptx = Presentation(BytesIO(client.get("/api/report/pptx?reference_date=2026-12-10", headers={"Authorization": f"Bearer {tok_empty}"}).content))
    assert len(empty_pptx.slides) == 3
    s3_empty = "\n".join(s.text for s in empty_pptx.slides[2].shapes if s.has_text_frame)
    assert "No transactions logged this month." in s3_empty

    # 2. Many transactions (50) + very long merchant name + large Indian amounts (1,25,000 / 15,00,000)
    many_expenses = [
        {
            "amount": 125000 if i == 0 else 250 + i,
            "type": "debit",
            "bucket": "Needs",
            "category": "Groceries",
            "date": "2026-12-05",
            "timestamp": 1796428800000 + i * 60000,
            "note": f"Very Long Synthetic Merchant Store Name Number {i} Exceeding Thirty Two Characters Easily",
        }
        for i in range(50)
    ]
    seed_user_data(client,
        "/api/user/data",
        json={
            "profile": {"profession": "Business Owner", "income": 1500000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            "expenses": many_expenses,
        },
        headers={"Authorization": f"Bearer {tok_heavy}"},
    )

    heavy_pdf = PdfReader(BytesIO(client.get("/api/report/pdf?reference_date=2026-12-10", headers={"Authorization": f"Bearer {tok_heavy}"}).content))
    # 50 rows at 22pt each (~26 rows per page) must paginate across >= 3 pages cleanly
    assert len(heavy_pdf.pages) >= 3
    all_pages_text = "\n".join(p.extract_text() for p in heavy_pdf.pages)
    assert "INR 15,00,000" in all_pages_text
    assert "INR 1,25,000" in all_pages_text
    assert "Transaction Ledger (Passbook View) - Continued" in all_pages_text
    assert "Very Long Synthetic Merchant S..." in all_pages_text


def test_dl_token_additional_edge_cases(client_and_session):
    """Covers expired dl_token on PDF, malformed dl_token, wrong-purpose on PPTX & /api/admin/analytics."""
    client, _ = client_and_session
    login_token = _register(client, "dl_edge_user")
    dl_token = client.post("/api/report/token", headers={"Authorization": f"Bearer {login_token}"}).json()["dl_token"]

    expired_dl = create_download_token(subject="dl_edge_user", public_id="u_edge", expires_delta=timedelta(seconds=-5))
    assert client.get(f"/api/report/pdf?dl_token={expired_dl}").json() == {"error": "Token expired"}
    assert client.get("/api/report/pdf?dl_token=not.a.jwt").status_code == 401
    assert client.get(f"/api/report/pptx?dl_token={login_token}").json() == {"error": "Invalid token purpose"}
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {dl_token}"}).status_code == 401


def test_production_safety_rejects_weak_jwt_and_wildcard_cors(monkeypatch):
    """Startup safety guard rejects wildcard CORS, weak/missing/default production JWT secrets, and Vercel SQLite."""
    from backend.database import Settings, validate_production_safety

    with pytest.raises(RuntimeError, match="wildcard"):
        validate_production_safety(Settings(app_env="development", cors_origins="*"))

    for bad_secret in ["", "too-short", "dev-only-insecure-secret-change-in-env", "change-me-to-a-long-random-secret"]:
        with pytest.raises(RuntimeError, match="JWT_SECRET"):
            validate_production_safety(
                Settings(app_env="production", jwt_secret_key=bad_secret, cors_origins="https://moneywise.example.com")
            )

    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(RuntimeError, match="SQLite"):
        validate_production_safety(
            Settings(
                app_env="production",
                database_url="sqlite:///./moneywise.db",
                jwt_secret_key="0123456789abcdef0123456789abcdef",
                cors_origins="https://moneywise.example.com",
            )
        )
    monkeypatch.delenv("VERCEL", raising=False)

    # Strong >= 32-char secret + Postgres + strict CORS passes cleanly
    validate_production_safety(
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://u:p@db:5432/moneywise",
            jwt_secret_key="0123456789abcdef0123456789abcdef",
            cors_origins="https://moneywise.example.com",
        )
    )
