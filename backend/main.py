"""FastAPI application entry point for MoneyWise (API + same-origin static frontend)."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.cli import sync_admin_usernames
from backend.database import (
    SessionLocal,
    get_db,
    get_settings,
    init_db,
    normalize_database_url,
    validate_production_safety,
)
from backend.routers import accounts, admin, analytics, auth, budgets, chat, feedback, goals, ingest, reports, subscriptions, transactions, user_data
from backend.schemas import HealthResponse
from backend.security import ApiError
from backend.routers import categorization

settings = get_settings()
validate_production_safety(settings)

DEFAULT_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def get_frontend_dist_dir() -> Path:
    """Resolve the built React frontend directory."""
    override = os.getenv("MONEYWISE_FRONTEND_DIST", "").strip()
    return Path(override) if override else DEFAULT_FRONTEND_DIST


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate runtime safety, initialize local SQLite only if non-production, and sync ADMIN_USERNAMES."""
    current = get_settings()
    validate_production_safety(current)
    if not current.is_production and normalize_database_url(current.database_url).startswith("sqlite"):
        init_db()
    if current.admin_username_list:
        with SessionLocal() as db:
            sync_admin_usernames(db, current.admin_username_list)
    yield


app = FastAPI(
    title="MoneyWise API",
    version="2.0.0",
    description="Python/FastAPI backend for MoneyWise Personal Wealth & 50/30/20 Engine",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach baseline OWASP HTTP security headers and CSP to every response."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=(self)")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    )
    if get_settings().is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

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


# Register all API routes and /health BEFORE static assets and SPA fallback
app.include_router(auth.router)
app.include_router(user_data.router)
app.include_router(transactions.router)
app.include_router(transactions.ledger_ops_router)
app.include_router(accounts.router)
app.include_router(budgets.meta_router)
app.include_router(budgets.budgets_router)
app.include_router(goals.router)
app.include_router(subscriptions.router)
app.include_router(ingest.router)
app.include_router(categorization.router)
app.include_router(analytics.router)
app.include_router(feedback.router)
app.include_router(reports.router)
app.include_router(admin.router)
app.include_router(chat.router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify application and database connectivity."""
    db.execute(text("SELECT 1"))
    return HealthResponse(
        status="ok",
        environment=get_settings().app_env,
        database="connected",
    )


@app.api_route("/api", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], include_in_schema=False)
@app.api_route("/api/{unmatched:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], include_in_schema=False)
def api_not_found(unmatched: str = "") -> JSONResponse:
    """Ensure unmatched /api/* routes ALWAYS return JSON 404 rather than SPA index.html."""
    suffix = f"/{unmatched}" if unmatched else ""
    return JSONResponse(status_code=404, content={"error": f"API endpoint '/api{suffix}' not found"})


@app.get("/", include_in_schema=False)
@app.get("/{spa_path:path}", include_in_schema=False)
def serve_frontend_spa(spa_path: str = ""):
    """Serve built static assets from frontend/dist and fall back to index.html for client-side routes."""
    if any(part.startswith(".") for part in spa_path.split("/") if part):
        return JSONResponse(status_code=404, content={"error": "Not found"})

    dist_root = get_frontend_dist_dir().resolve()
    index_file = dist_root / "index.html"
    if not index_file.is_file():
        return JSONResponse(
            status_code=404,
            content={"error": "Frontend bundle not built. Run 'npm --prefix frontend run build' or start Vite dev server."},
        )

    if spa_path:
        candidate = (dist_root / spa_path).resolve()
        try:
            if candidate.is_relative_to(dist_root) and candidate.is_file():
                return FileResponse(str(candidate))
        except ValueError:
            pass

    return FileResponse(str(index_file), media_type="text/html")
