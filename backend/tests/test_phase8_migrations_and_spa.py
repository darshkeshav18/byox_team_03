"""Phase 8 tests: Alembic schema parity with ORM models, Neon/PgBouncer URLs, admin sync, and SPA routing."""

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from backend import models
from backend.cli import sync_admin_usernames
from backend.database import (
    Base,
    Settings,
    create_db_engine,
    get_db,
    get_direct_database_url,
    init_db,
    normalize_database_url,
)
from backend.main import app
from backend.security import hash_password


def test_alembic_upgrade_from_baseline_matches_sqlalchemy_models(tmp_path):
    """Upgrade an isolated baseline database to head, then check the model schema."""
    db_file = tmp_path / "alembic_fresh.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0001_initial")
    command.upgrade(cfg, "0002_ledger_save")
    command.upgrade(cfg, "head")
    # Running a second time is a safe no-op
    command.upgrade(cfg, "head")

    migrated_engine = create_db_engine(db_url)
    try:
        with migrated_engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == "0005_merchant_preferences"
            mc = MigrationContext.configure(conn)
            diff = compare_metadata(mc, Base.metadata)
        assert diff == [], f"Schema drift detected between Alembic head and models.py: {diff}"
    finally:
        migrated_engine.dispose()


def test_serverless_safe_admin_sync_zero_queries_and_atomic_update(tmp_path):
    """Empty ADMIN_USERNAMES issues 0 SQL statements; non-empty uses atomic conditional UPDATE."""
    db_file = tmp_path / "admin_sync.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(target_engine=test_engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    with session_factory() as db:
        db.add(
            models.User(
                public_id="u_alice",
                username="Alice",
                username_lower="alice",
                email="alice@example.com",
                password_hash=hash_password("Password123!"),
                is_admin=False,
            )
        )
        db.commit()

        executed_sql: list[str] = []

        @event.listens_for(test_engine, "before_cursor_execute")
        def _record_sql(_conn, _cursor, statement, _params, _ctx, _many):
            executed_sql.append(statement)

        # 1. Empty list -> strictly zero queries
        assert sync_admin_usernames(db, []) == []
        assert executed_sql == []

        # 2. Existing user promoted via one atomic conditional UPDATE; nonexistent user not created
        promoted = sync_admin_usernames(db, ["alice", "ghost_user"])
        assert promoted == ["Alice"]
        assert len(executed_sql) == 1
        assert "UPDATE users" in executed_sql[0]
        assert db.query(models.User).filter_by(username_lower="ghost_user").first() is None
        assert db.query(models.User).filter_by(username_lower="alice").one().is_admin is True

        # 3. Re-running promotes nobody again
        assert sync_admin_usernames(db, ["alice"]) == []

    test_engine.dispose()


def test_neon_url_normalization_and_direct_vs_pooled(monkeypatch):
    """Direct URL prefers unpooled Neon env vars; serverless Postgres uses NullPool + PgBouncer-safe args."""
    assert (
        normalize_database_url("postgres://user:pass@ep-cool-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require")
        == "postgresql+psycopg://user:pass@ep-cool-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require"
    )

    s = Settings(
        database_url="postgresql://user:pass@ep-cool-pooler.aws.neon.tech/neondb?sslmode=require",
        database_url_unpooled="postgresql://user:pass@ep-cool.aws.neon.tech/neondb?sslmode=require",
    )
    assert "ep-cool.aws.neon.tech" in get_direct_database_url(s)

    monkeypatch.setenv("VERCEL", "1")
    from unittest.mock import MagicMock, patch
    from backend.database import get_settings

    get_settings.cache_clear()
    try:
        fake_engine = MagicMock()
        with patch("backend.database.create_engine", return_value=fake_engine) as mock_ce:
            create_db_engine(
                "postgresql://user:pass@ep-cool-pooler.aws.neon.tech/neondb?sslmode=require"
            )
            mock_ce.assert_called_once()
            called_url = mock_ce.call_args.args[0]
            called_kwargs = mock_ce.call_args.kwargs
            assert called_url.startswith("postgresql+psycopg://")
            assert "sslmode=require" in called_url
            assert called_kwargs["poolclass"] is NullPool
            assert called_kwargs["connect_args"] == {"prepare_threshold": None}
    finally:
        monkeypatch.delenv("VERCEL", raising=False)
        get_settings.cache_clear()


def test_spa_fallback_and_api_route_ordering(tmp_path, monkeypatch):
    """Static assets & /admin resolve to built SPA while /api/* never falls back to index.html."""
    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<!doctype html><html><body>MoneyWise SPA</body></html>", encoding="utf-8")
    (dist_dir / "assets" / "app.js").write_text("console.log('moneywise');", encoding="utf-8")
    monkeypatch.setenv("MONEYWISE_FRONTEND_DIST", str(dist_dir))

    db_file = tmp_path / "spa_test.db"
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
    try:
        with TestClient(app) as client:
            root_res = client.get("/")
            assert root_res.status_code == 200
            assert "MoneyWise SPA" in root_res.text

            admin_res = client.get("/admin")
            assert admin_res.status_code == 200
            assert "MoneyWise SPA" in admin_res.text

            asset_res = client.get("/assets/app.js")
            assert asset_res.status_code == 200
            assert "console.log('moneywise')" in asset_res.text

            health_res = client.get("/health")
            assert health_res.status_code == 200
            assert health_res.json()["status"] == "ok"

            missing_api = client.get("/api/nonexistent-route")
            assert missing_api.status_code == 404
            assert "error" in missing_api.json()
            assert "MoneyWise SPA" not in missing_api.text
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
