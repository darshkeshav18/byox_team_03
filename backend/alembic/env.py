"""Alembic migration environment using the direct/unpooled DB URL."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool

from backend import models  # noqa: F401
from backend.database import Base, create_db_engine, get_direct_database_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_url() -> str:
    override = config.get_main_option("sqlalchemy.url")
    if override:
        return override
    return get_direct_database_url()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _resolve_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=url.startswith("sqlite"),
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode via the direct/unpooled connection."""
    url = _resolve_url()
    connectable = create_db_engine(url, direct=True) if config.get_main_option("sqlalchemy.url") else create_db_engine(direct=True)
    try:
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=url.startswith("sqlite"),
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        if connectable.pool is not None and not isinstance(connectable.pool, pool.NullPool):
            connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
