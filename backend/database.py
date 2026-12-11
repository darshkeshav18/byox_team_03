"""Database engine, session management, and environment settings."""

import os
from collections.abc import Generator
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

GEMINI_CHAT_MODEL_DEFAULT = "gemini-3.5-flash-lite"
GEMINI_EMBEDDING_MODEL_DEFAULT = "gemini-embedding-2"

_WEAK_JWT_SECRETS = {
    "",
    "dev-only-insecure-secret-change-in-env",
    "change-me-to-a-long-random-secret",
    "replace-with-32-plus-char-random-secret-before-production",
    "secret",
    "changeme",
    "your-secret-key",
    "jwt-secret",
    "moneywise-secret",
}


def normalize_database_url(raw_url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs to use psycopg v3 driver."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_env: str = "development"
    backend_port: int = 8000
    database_url: str = Field(
        default="sqlite:///./moneywise.db",
        validation_alias=AliasChoices(
            "DATABASE_URL",
            "POSTGRES_URL",
            "database_url",
            "postgres_url",
        ),
    )
    database_url_unpooled: str = Field(
        default="",
        validation_alias=AliasChoices(
            "DATABASE_URL_UNPOOLED",
            "POSTGRES_URL_NON_POOLING",
            "DIRECT_DATABASE_URL",
            "database_url_unpooled",
            "postgres_url_non_pooling",
        ),
    )
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-env",
        validation_alias=AliasChoices("JWT_SECRET_KEY", "JWT_SECRET", "jwt_secret_key", "jwt_secret"),
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080  # 7 days
    admin_usernames: str = ""
    llm_provider: str = ""
    chat_public_enabled: bool = False
    chat_edit_enabled: bool = False
    chat_skills_enabled: bool = True
    chat_sql_enabled: bool = False
    chat_sql_disclosure_enabled: bool = False
    gemini_sql_model: Literal["gemini-3.5-flash-lite", "gemini-4-hydrogen"] | None = None
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"
    ollama_model: str = "qwen3:8b"
    ollama_base_url: str = ""
    ollama_api_token: SecretStr = SecretStr("")
    chat_text_allowlist: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    gemini_chat_model: Literal["gemini-3.5-flash-lite", "gemini-4-hydrogen"] = GEMINI_CHAT_MODEL_DEFAULT
    gemini_embedding_model: Literal["gemini-embedding-2"] = GEMINI_EMBEDDING_MODEL_DEFAULT
    gemini_paid_service_confirmed: bool = False
    gemini_free_tier_confirmed: bool = False
    embeddings_enabled: bool = False
    chat_daily_cost_microusd: int = Field(default=500_000, gt=0)
    embedding_daily_cost_microusd: int = Field(default=50_000, gt=0)
    ai_monthly_cost_microusd: int = Field(default=15_000_000, gt=0)
    chat_daily_user_limit: int = Field(default=30, gt=0)
    chat_daily_global_limit: int = Field(default=10, gt=0)
    chat_minute_user_limit: int = Field(default=30, gt=0)
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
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
    def is_serverless(self) -> bool:
        """Return True when running inside Vercel serverless runtime."""
        return os.getenv("VERCEL") == "1" or bool(os.getenv("VERCEL_ENV"))

    @property
    def is_production(self) -> bool:
        """Return True when running in production or Vercel deployment runtime."""
        env_name = self.app_env.strip().lower()
        if env_name in {"production", "prod"}:
            return True
        if env_name != "test" and (os.getenv("VERCEL_ENV") == "production" or os.getenv("VERCEL") == "1"):
            return True
        return False


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


def get_direct_database_url(target_settings: Settings | None = None) -> str:
    """Return unpooled/direct DB URL for Alembic & CLI commands, falling back to DATABASE_URL."""
    cfg = target_settings or get_settings()
    raw = cfg.database_url_unpooled.strip() or cfg.database_url.strip()
    return normalize_database_url(raw)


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
        if cfg.is_serverless and normalize_database_url(cfg.database_url).startswith("sqlite"):
            raise RuntimeError(
                "SQLite cannot be used in Vercel serverless production. Configure Postgres via DATABASE_URL."
            )


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all ORM models."""


def create_db_engine(database_url: str | None = None, *, direct: bool = False):
    """Create a SQLAlchemy engine safe for SQLite, Docker Postgres, or Neon PgBouncer."""
    cfg = get_settings()
    raw_url = database_url or (get_direct_database_url(cfg) if direct else cfg.database_url)
    url = normalize_database_url(raw_url)
    is_sqlite = url.startswith("sqlite")

    engine_kwargs: dict = {}
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Disable psycopg3 automatic server-side prepared statements for PgBouncer transaction pool compatibility
        engine_kwargs["connect_args"] = {"prepare_threshold": None}
        if cfg.is_serverless and not direct:
            engine_kwargs["poolclass"] = NullPool
        else:
            engine_kwargs["pool_pre_ping"] = True

    engine = create_engine(url, **engine_kwargs)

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
    """Create all relational tables directly (intended only for ephemeral SQLite tests & local quick-start)."""
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
