"""Subscriptions CRUD, activity tracking, and merged recurring summary routes."""

import secrets
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Subscription, Transaction, User, UserProfile
from backend.routers.user_data import serialize_transaction
from backend.security import ApiError, get_current_user
from backend.services.budget_503020 import effective_income
from backend.services.subscriptions import compute_subscriptions_summary

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])


class SubscriptionCreateRequest(BaseModel):
    """Create or update a recurring subscription."""

    name: str = Field(min_length=1, max_length=128)
    cost: float = Field(gt=0)
    billingDate: int = Field(ge=1, le=31)
    lastUsedDate: str = Field(min_length=10, max_length=10)


@router.get("")
def list_subscriptions(
    reference_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return merged subscriptions summary (manual + recurring ledger items)."""
    subs = db.query(Subscription).filter(Subscription.user_id == current_user.id).order_by(Subscription.id.asc()).all()
    txns = db.query(Transaction).filter(Transaction.user_id == current_user.id).all()
    profile_row = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()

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
    exp_dicts = [serialize_transaction(t).model_dump() for t in txns]

    base_inc = profile_row.income if profile_row else 0.0
    wants_split = profile_row.wants_split if profile_row else 30
    eff_inc = effective_income(base_inc, exp_dicts, reference_date=reference_date)
    wants_budget = eff_inc * (wants_split / 100.0)

    return compute_subscriptions_summary(
        sub_dicts,
        exp_dicts,
        wants_budget=wants_budget,
        reference_date=reference_date,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_subscription(
    payload: SubscriptionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a subscription and auto-log its recurring Wants/OTT expense."""
    name = payload.name.strip()
    sub = Subscription(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        name=name,
        cost=payload.cost,
        billing_date=payload.billingDate,
        last_used_date=payload.lastUsedDate,
    )
    db.add(sub)

    month_prefix = datetime.now(timezone.utc).strftime("%Y-%m")
    linked_txn = Transaction(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        amount=payload.cost,
        txn_type="debit",
        bucket="Wants",
        category="OTT Subscriptions",
        txn_date=f"{month_prefix}-{payload.billingDate:02d}",
        note=f"Subscription: {name}",
        is_recurring=True,
        is_investment=False,
        asset_type="",
        source_type="web",
    )
    db.add(linked_txn)
    db.commit()
    db.refresh(sub)

    return {
        "success": True,
        "subscription": {
            "id": sub.external_id,
            "name": sub.name,
            "cost": sub.cost,
            "billingDate": sub.billing_date,
            "lastUsedDate": sub.last_used_date,
        },
    }


@router.put("/{sub_id}")
def update_subscription(
    sub_id: str,
    payload: SubscriptionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Update a subscription and sync its associated recurring Wants expense."""
    sub = (
        db.query(Subscription)
        .filter(Subscription.user_id == current_user.id, Subscription.external_id == sub_id)
        .first()
    )
    if sub is None:
        raise ApiError(404, "Subscription not found")

    old_name = sub.name
    new_name = payload.name.strip()
    sub.name = new_name
    sub.cost = payload.cost
    sub.billing_date = payload.billingDate
    sub.last_used_date = payload.lastUsedDate

    linked_txn = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            Transaction.is_recurring.is_(True),
            Transaction.note == f"Subscription: {old_name}",
        )
        .first()
    )
    if linked_txn is not None:
        linked_txn.amount = payload.cost
        linked_txn.note = f"Subscription: {new_name}"
        month_prefix = linked_txn.txn_date[:7]
        linked_txn.txn_date = f"{month_prefix}-{payload.billingDate:02d}"

    db.commit()
    return {
        "success": True,
        "subscription": {
            "id": sub.external_id,
            "name": sub.name,
            "cost": sub.cost,
            "billingDate": sub.billing_date,
            "lastUsedDate": sub.last_used_date,
        },
    }


@router.delete("/{sub_id}")
def delete_subscription(
    sub_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a tracked subscription."""
    sub = (
        db.query(Subscription)
        .filter(Subscription.user_id == current_user.id, Subscription.external_id == sub_id)
        .first()
    )
    if sub is None:
        raise ApiError(404, "Subscription not found")
    db.delete(sub)
    db.commit()
    return {"success": True}


@router.post("/{sub_id}/mark-used")
def mark_subscription_used(
    sub_id: str,
    today_date: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Update lastUsedDate to today for a manual or ledger-derived subscription."""
    mark_date = today_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    sub = (
        db.query(Subscription)
        .filter(Subscription.user_id == current_user.id, Subscription.external_id == sub_id)
        .first()
    )
    if sub is not None:
        sub.last_used_date = mark_date
        db.commit()
        return {"success": True, "lastUsedDate": mark_date}

    txn = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.external_id == sub_id)
        .first()
    )
    if txn is not None:
        txn.txn_date = mark_date
        db.commit()
        return {"success": True, "lastUsedDate": mark_date}

    raise ApiError(404, "Subscription not found")
