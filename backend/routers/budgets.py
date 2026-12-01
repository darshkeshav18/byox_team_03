"""Budgets, 50/30/20 summary, and canonical metadata constants routes."""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Transaction, User, UserProfile
from backend.routers.user_data import serialize_transaction
from backend.schemas import BudgetSplitsSchema
from backend.security import get_current_user
from backend.services.budget_503020 import (
    compute_dashboard_summary,
    compute_food_delivery_stats,
    compute_investment_summary,
    compute_mom_history,
    compute_monthly_audit,
    compute_monthly_spent_by_category,
    evaluate_budget_alerts,
    normalize_splits,
)
from backend.services.constants import (
    BUDGET_WARNING_THRESHOLDS,
    CATEGORIES_MAPPING,
    INVESTMENT_ASSET_TYPES,
)

meta_router = APIRouter(prefix="/api/meta", tags=["meta"])
budgets_router = APIRouter(prefix="/api/budgets", tags=["budgets"])


class NormalizeSplitsRequest(BaseModel):
    """Request to auto-balance 50/30/20 sliders."""

    needs: int = Field(ge=0, le=100)
    wants: int = Field(ge=0, le=100)
    savings: int = Field(ge=0, le=100)
    active_slider: str = "needs"


class UpdateBudgetSplitsRequest(BaseModel):
    """Update user's net monthly income and 50/30/20 split allocations."""

    income: float = Field(ge=1000)
    budgetSplits: BudgetSplitsSchema

    @model_validator(mode="after")
    def _valid(self) -> "UpdateBudgetSplitsRequest":
        return self


@meta_router.get("/constants")
def get_constants() -> dict:
    """Expose canonical asset types, category mappings, and alert thresholds."""
    return {
        "assetTypes": INVESTMENT_ASSET_TYPES,
        "categoriesMapping": CATEGORIES_MAPPING,
        "warningThresholds": BUDGET_WARNING_THRESHOLDS,
    }


@budgets_router.post("/splits/normalize")
def normalize_budget_splits(payload: NormalizeSplitsRequest) -> dict[str, int]:
    """Auto-balance Needs/Wants/Savings splits to total exactly 100%."""
    return normalize_splits(
        needs=payload.needs,
        wants=payload.wants,
        savings=payload.savings,
        active_slider=payload.active_slider,
    )


@budgets_router.put("/splits")
def update_budget_splits(
    payload: UpdateBudgetSplitsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Persist updated income and 50/30/20 splits for the authenticated user."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    if profile is None:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)

    profile.income = payload.income
    profile.needs_split = payload.budgetSplits.needs
    profile.wants_split = payload.budgetSplits.wants
    profile.savings_split = payload.budgetSplits.savings
    db.commit()

    return {
        "success": True,
        "income": profile.income,
        "budgetSplits": {
            "needs": profile.needs_split,
            "wants": profile.wants_split,
            "savings": profile.savings_split,
        },
    }


@budgets_router.get("/summary")
def get_budget_summary(
    reference_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Compute unified dashboard, analytics, investment, audit, and alert metrics."""
    profile_row = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    txns = db.query(Transaction).filter(Transaction.user_id == current_user.id).all()

    profile_dict = (
        {
            "profession": profile_row.profession,
            "income": profile_row.income,
            "budgetSplits": {
                "needs": profile_row.needs_split,
                "wants": profile_row.wants_split,
                "savings": profile_row.savings_split,
            },
        }
        if profile_row is not None
        else {"profession": "Salaried", "income": 0.0, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}}
    )

    expense_dicts = [serialize_transaction(t).model_dump() for t in txns]

    return {
        "dashboard": compute_dashboard_summary(profile_dict, expense_dicts, reference_date=reference_date),
        "investments": compute_investment_summary(profile_dict, expense_dicts, reference_date=reference_date),
        "analytics": {
            "foodDelivery": compute_food_delivery_stats(expense_dicts, reference_date=reference_date),
            "momHistory": compute_mom_history(profile_dict, expense_dicts, reference_date=reference_date),
            "categoryBreakdown": compute_monthly_spent_by_category(expense_dicts, reference_date=reference_date),
        },
        "audit": compute_monthly_audit(profile_dict, expense_dicts, reference_date=reference_date),
        "alerts": evaluate_budget_alerts(profile_dict, expense_dicts, reference_date=reference_date),
    }
