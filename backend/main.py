"""FastAPI application entry point for MoneyWise."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import get_db, get_settings, init_db
from backend.schemas import HealthResponse

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize relational tables on application startup."""
    init_db()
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


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify application and database connectivity."""
    db.execute(text("SELECT 1"))
    return HealthResponse(
        status="ok",
        environment=settings.app_env,
        database="connected",
    )
