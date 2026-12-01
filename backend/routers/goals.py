"""Savings Goals CRUD and extra-saving contribution routes."""

import secrets
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import SavingsGoal, Transaction, User, UserProfile
from backend.routers.user_data import serialize_transaction
from backend.security import ApiError, get_current_user
from backend.services.budget_503020 import compute_goal_progress, effective_income

router = APIRouter(prefix="/api/goals", tags=["goals"])


class GoalCreateRequest(BaseModel):
    """Create or update a savings goal."""

    name: str = Field(min_length=1, max_length=128)
    target: float = Field(gt=0)
    linkedSplitPercent: int = Field(ge=1, le=100)


class GoalContributionRequest(BaseModel):
    """Add an extra one-off contribution to a savings goal."""

    amount: float = Field(gt=0)
    date: str | None = None


def _load_goal_context(db: Session, user: User, reference_date: date | None = None):
    profile_row = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    expense_dicts = [serialize_transaction(t).model_dump() for t in txns]
    base_inc = profile_row.income if profile_row else 0.0
    savings_split = profile_row.savings_split if profile_row else 20
    eff_inc = effective_income(base_inc, expense_dicts, reference_date=reference_date)
    return eff_inc, savings_split, expense_dicts


@router.get("")
def list_goals(
    reference_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """List user's savings goals with accumulated progress and ETA."""
    eff_inc, savings_split, expense_dicts = _load_goal_context(db, current_user, reference_date)
    rows = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).order_by(SavingsGoal.id.asc()).all()
    goals_out = [
        compute_goal_progress(
            {
                "id": g.external_id,
                "name": g.name,
                "target": g.target,
                "linkedSplitPercent": g.linked_split_percent,
                "createdAt": g.created_date,
            },
            effective_inc=eff_inc,
            savings_split=savings_split,
            expenses=expense_dicts,
            reference_date=reference_date,
        )
        for g in rows
    ]
    return {"goals": goals_out}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a named savings goal enforcing <= 100% total linked split."""
    existing = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).all()
    active_splits = sum(g.linked_split_percent for g in existing)
    if active_splits + payload.linkedSplitPercent > 100:
        raise ApiError(400, f"Capacity overflow. Remaining: {100 - active_splits}%")

    goal = SavingsGoal(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        name=payload.name.strip(),
        target=payload.target,
        linked_split_percent=payload.linkedSplitPercent,
        created_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)

    eff_inc, savings_split, expense_dicts = _load_goal_context(db, current_user)
    return {
        "success": True,
        "goal": compute_goal_progress(
            {
                "id": goal.external_id,
                "name": goal.name,
                "target": goal.target,
                "linkedSplitPercent": goal.linked_split_percent,
                "createdAt": goal.created_date,
            },
            effective_inc=eff_inc,
            savings_split=savings_split,
            expenses=expense_dicts,
        ),
    }


@router.put("/{goal_id}")
def update_goal(
    goal_id: str,
    payload: GoalCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Update a goal and sync linked Goal Injection transaction notes."""
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id, SavingsGoal.external_id == goal_id)
        .first()
    )
    if goal is None:
        raise ApiError(404, "Savings goal not found")

    other_goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id, SavingsGoal.external_id != goal_id)
        .all()
    )
    active_splits = sum(g.linked_split_percent for g in other_goals)
    if active_splits + payload.linkedSplitPercent > 100:
        raise ApiError(400, f"Capacity overflow. Remaining: {100 - active_splits}%")

    old_name = goal.name
    new_name = payload.name.strip()
    goal.name = new_name
    goal.target = payload.target
    goal.linked_split_percent = payload.linkedSplitPercent

    if old_name != new_name:
        txns = (
            db.query(Transaction)
            .filter(Transaction.user_id == current_user.id, Transaction.bucket == "Savings")
            .all()
        )
        for txn in txns:
            if f"Goal Injection: {old_name}" in txn.note:
                txn.note = txn.note.replace(f"Goal Injection: {old_name}", f"Goal Injection: {new_name}")

    db.commit()
    eff_inc, savings_split, expense_dicts = _load_goal_context(db, current_user)
    return {
        "success": True,
        "goal": compute_goal_progress(
            {
                "id": goal.external_id,
                "name": goal.name,
                "target": goal.target,
                "linkedSplitPercent": goal.linked_split_percent,
                "createdAt": goal.created_date,
            },
            effective_inc=eff_inc,
            savings_split=savings_split,
            expenses=expense_dicts,
        ),
    }


@router.delete("/{goal_id}")
def delete_goal(
    goal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a savings goal."""
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id, SavingsGoal.external_id == goal_id)
        .first()
    )
    if goal is None:
        raise ApiError(404, "Savings goal not found")
    db.delete(goal)
    db.commit()
    return {"success": True}


@router.post("/{goal_id}/contribute", status_code=status.HTTP_201_CREATED)
def contribute_to_goal(
    goal_id: str,
    payload: GoalContributionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Log an extra Savings contribution linked to the named goal."""
    goal = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id, SavingsGoal.external_id == goal_id)
        .first()
    )
    if goal is None:
        raise ApiError(404, "Savings goal not found")

    txn_date = payload.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    txn = Transaction(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        amount=payload.amount,
        txn_type="debit",
        bucket="Savings",
        category="Emergency Fund",
        txn_date=txn_date,
        note=f"Goal Injection: {goal.name}",
        is_recurring=False,
        is_investment=False,
        asset_type="",
        source_type="web",
    )
    db.add(txn)
    db.commit()

    eff_inc, savings_split, expense_dicts = _load_goal_context(db, current_user)
    return {
        "success": True,
        "goal": compute_goal_progress(
            {
                "id": goal.external_id,
                "name": goal.name,
                "target": goal.target,
                "linkedSplitPercent": goal.linked_split_percent,
                "createdAt": goal.created_date,
            },
            effective_inc=eff_inc,
            savings_split=savings_split,
            expenses=expense_dicts,
        ),
    }
