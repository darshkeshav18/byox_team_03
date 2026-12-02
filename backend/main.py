"""FastAPI application entry point for MoneyWise."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.cli import sync_admin_usernames
from backend.database import SessionLocal, get_db, get_settings, init_db, validate_production_safety
from backend.routers import admin, auth, budgets, goals, ingest, reports, subscriptions, transactions, user_data
from backend.schemas import HealthResponse
from backend.security import ApiError

settings = get_settings()
validate_production_safety(settings)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate runtime safety, initialize tables, and sync existing ADMIN_USERNAMES."""
    validate_production_safety(get_settings())
    init_db()
    with SessionLocal() as db:
        sync_admin_usernames(db)
    yield


app = FastAPI(
    title="MoneyWise API",
    version="2.0.0",
    description="Python/FastAPI backend for MoneyWise Personal Wealth & 50/30/20 Engine",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ApiError)
async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    """Return {'error': message} payloads matching the original Express API contract."""
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


app.include_router(auth.router)
app.include_router(user_data.router)
app.include_router(transactions.router)
app.include_router(budgets.meta_router)
app.include_router(budgets.budgets_router)
app.include_router(goals.router)
app.include_router(subscriptions.router)
app.include_router(ingest.router)
app.include_router(reports.router)
app.include_router(admin.router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify application and database connectivity."""
    db.execute(text("SELECT 1"))
    return HealthResponse(
        status="ok",
        environment=settings.app_env,
        database="connected",
    )
