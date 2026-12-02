"""Database engine, session management, and environment settings."""

import os
from collections.abc import Generator
from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

_WEAK_JWT_SECRETS = {
    "",
    "dev-only-insecure-secret-change-in-env",
    "change-me-to-a-long-random-secret",
    "secret",
    "changeme",
    "your-secret-key",
    "jwt-secret",
    "moneywise-secret",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_env: str = "development"
    backend_port: int = 8000
    database_url: str = "sqlite:///./moneywise.db"
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-env",
        validation_alias=AliasChoices("JWT_SECRET_KEY", "JWT_SECRET", "jwt_secret_key", "jwt_secret"),
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080  # 7 days
    admin_usernames: str = ""
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """Return configured CORS origins as a stripped list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_username_list(self) -> list[str]:
        """Return configured ADMIN_USERNAMES in lowercase for startup sync."""
        return [u.strip().lower() for u in self.admin_usernames.split(",") if u.strip()]

    @property
    def is_production(self) -> bool:
        """Return True when running in production or Vercel deployment runtime."""
        env_name = self.app_env.strip().lower()
        if env_name in {"production", "prod"}:
            return True
        if env_name != "test" and (os.getenv("VERCEL_ENV") == "production" or os.getenv("VERCEL") == "1"):
            return True
        return False


def validate_production_safety(target_settings: Settings | None = None) -> None:
    """Fail fast on insecure CORS wildcards, weak production JWT secrets, or serverless SQLite."""
    cfg = target_settings or get_settings()
    origins = cfg.cors_origin_list
    if any(origin == "*" for origin in origins):
        raise RuntimeError("Unsafe CORS_ORIGINS configuration: wildcard '*' is forbidden.")

    if cfg.is_production:
        secret = cfg.jwt_secret_key.strip()
        if not secret or len(secret) < 32 or secret.lower() in _WEAK_JWT_SECRETS:
            raise RuntimeError(
                "Unsafe JWT_SECRET / JWT_SECRET_KEY in production: must be set, at least 32 characters, "
                "and not a placeholder/default value."
            )
        if (os.getenv("VERCEL") == "1" or bool(os.getenv("VERCEL_ENV"))) and cfg.database_url.strip().startswith("sqlite"):
            raise RuntimeError(
                "SQLite cannot be used in Vercel serverless production. Configure Postgres via DATABASE_URL."
            )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all ORM models."""


def create_db_engine(database_url: str | None = None):
    """Create a SQLAlchemy engine configured for SQLite or Postgres."""
    url = database_url or get_settings().database_url
    is_sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=not is_sqlite)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db(target_engine=None) -> None:
    """Create all relational tables if they do not exist."""
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
