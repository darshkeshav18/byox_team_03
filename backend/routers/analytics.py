"""Analytics endpoints including Financial Health Score & historical trend (/api/analytics/health-score)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from backend.database import get_db
from backend.models import Subscription, Transaction, User, UserProfile
from backend.routers.user_data import serialize_transaction
from backend.security import get_current_user
from backend.services.health_score import compute_financial_health_score

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


class HealthFactorSchema(BaseModel):
    key: str
    label: str
    weight: int
    score: int
    detail: str


class HealthTrendPointSchema(BaseModel):
    month: str
    label: str
    score: int
    hasActivity: bool


class FinancialHealthResponse(BaseModel):
    score: int
    grade: str
    deltaVsPrevious: int
    weakestFactor: str
    factors: list[HealthFactorSchema]
    trend: list[HealthTrendPointSchema]
    referenceDate: str


@router.get("/health-score", response_model=FinancialHealthResponse)
def get_financial_health_score(
    reference_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinancialHealthResponse:
    """Compute authenticated user's 0-100 weighted Financial Health Score and 6-month trend."""
    prof = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    profile_dict = (
        {
            "profession": prof.profession,
            "income": prof.income,
            "budgetSplits": {
                "needs": prof.needs_split,
                "wants": prof.wants_split,
                "savings": prof.savings_split,
            },
        }
        if prof is not None
        else {"profession": "Salaried", "income": 50000.0, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}}
    )
    txns = (
        db.query(Transaction)
        .options(joinedload(Transaction.account))
        .filter(Transaction.user_id == current_user.id)
        .all()
    )
    subs = db.query(Subscription).filter(Subscription.user_id == current_user.id).all()

    expenses = [serialize_transaction(t).model_dump() for t in txns]
    sub_dicts = [
        {
            "id": s.external_id,
            "name": s.name,
            "cost": s.cost,
            "billingDate": s.billing_date,
            "lastUsedDate": s.last_used_date,
        }
        for s in subs
    ]
    res = compute_financial_health_score(profile_dict, expenses, sub_dicts, reference_date=reference_date)
    return FinancialHealthResponse(**res)
