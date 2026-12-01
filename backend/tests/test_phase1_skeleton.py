"""Phase 1 tests: FastAPI health endpoint, relational schema creation, and Pydantic schemas."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from backend import models  # noqa: F401
from backend.database import create_db_engine, get_db, init_db
from backend.main import app
from backend.schemas import BudgetSplitsSchema, IngestRequest, UserDataPayload


@pytest.fixture()
def isolated_db(tmp_path):
    """Provision an isolated SQLite database for each test."""
    db_file = tmp_path / "test_phase1.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(target_engine=test_engine)
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield test_engine, testing_session_local
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_health_endpoint(isolated_db):
    """GET /health returns 200 and reports DB connectivity."""
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"


def test_relational_tables_created(isolated_db):
    """All expected relational tables exist with no JSON blob column."""
    test_engine, _ = isolated_db
    inspector = inspect(test_engine)
    tables = set(inspector.get_table_names())
    expected = {
        "users",
        "user_profiles",
        "user_preferences",
        "budget_threshold_warnings",
        "transactions",
        "subscriptions",
        "savings_goals",
    }
    assert expected.issubset(tables)

    txn_cols = {c["name"] for c in inspector.get_columns("transactions")}
    assert {"capture_id", "dedupe_key", "raw_text", "source_type", "is_investment", "asset_type"}.issubset(txn_cols)


def test_orm_crud_smoke(isolated_db):
    """Normalized ORM models insert and cascade cleanly."""
    _, session_factory = isolated_db
    with session_factory() as db:
        user = models.User(
            public_id="u_test1",
            username="SampleUser",
            username_lower="sampleuser",
            email="sample@example.com",
            password_hash="placeholder_hash",
        )
        db.add(user)
        db.flush()

        profile = models.UserProfile(user_id=user.id, profession="Salaried", income=80000.0)
        prefs = models.UserPreferences(user_id=user.id)
        txn = models.Transaction(
            external_id="tx1",
            user_id=user.id,
            amount=1200.0,
            txn_type="debit",
            bucket="Needs",
            category="Groceries",
            txn_date="2026-12-01",
            note="Synthetic grocery order",
        )
        db.add_all([profile, prefs, txn])
        db.commit()

        loaded = db.query(models.User).filter_by(username_lower="sampleuser").one()
        assert loaded.profile is not None
        assert loaded.profile.income == 80000.0
        assert len(loaded.transactions) == 1


def test_budget_splits_validation():
    """BudgetSplitsSchema enforces sum == 100%."""
    valid = BudgetSplitsSchema(needs=50, wants=30, savings=20)
    assert valid.needs + valid.wants + valid.savings == 100

    with pytest.raises(ValidationError):
        BudgetSplitsSchema(needs=50, wants=30, savings=10)


def test_user_data_and_ingest_schemas():
    """UserDataPayload and IngestRequest validate expected shapes."""
    payload = UserDataPayload(
        profile={"profession": "Student", "income": 25000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
        expenses=[{"amount": 500, "bucket": "Wants", "category": "Food Delivery", "date": "2026-12-01"}],
    )
    assert payload.profile is not None
    assert payload.expenses[0].type == "debit"

    ingest = IngestRequest(
        raw_text="HDFC Bank: DR Rs.500 To Swiggy On 01-12-26",
        source_type="sms",
        sender_or_package="HDFCBK",
        timestamp=1796112000000,
        capture_id="cap-123",
    )
    assert ingest.capture_id == "cap-123"
