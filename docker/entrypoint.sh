#!/bin/sh
set -eu

echo "Running Alembic database migrations..."
if ! alembic upgrade head; then
    echo "ERROR: Alembic migration failed! Refusing to start application." >&2
    exit 1
fi

exec uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
