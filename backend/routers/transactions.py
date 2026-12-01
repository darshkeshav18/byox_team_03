"""Single transaction endpoint (/api/transaction/add) with 5-second dedupe."""

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Transaction, User
from backend.routers.user_data import serialize_transaction
from backend.schemas import SingleTransactionRequest, SingleTransactionResponse
from backend.security import ApiError, get_current_user

router = APIRouter(prefix="/api/transaction", tags=["transactions"])


def _map_bucket_and_category(txn_type: str, raw_category: str | None) -> tuple[str, str, bool]:
    """Map raw type + category string to canonical MoneyWise bucket and subcategory."""
    is_credit = txn_type.lower().strip() == "credit"
    if is_credit:
        return "Savings", "Other Income", True

    clean_cat = (raw_category or "").lower().strip()
    if clean_cat == "uncategorized":
        return "Uncategorized", "Uncategorized", False
    if clean_cat.startswith("need"):
        return "Needs", "Other Needs", False
    if clean_cat.startswith("want"):
        return "Wants", "Other Wants", False
    if clean_cat.startswith("saving"):
        return "Savings", "Other Savings", False
    return "Wants", "Other Wants", False


@router.post("/add", response_model=SingleTransactionResponse)
def add_transaction(
    payload: SingleTransactionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SingleTransactionResponse:
    """Add a single transaction or update an existing one within the 5-second dedupe window."""
    if payload.amount is None or not payload.type.strip():
        raise ApiError(400, "Amount and type are required")

    amount = float(payload.amount)
    bucket, sub_category, is_credit = _map_bucket_and_category(payload.type, payload.category)
    canonical_type = "credit" if is_credit else "debit"

    if payload.timestamp is not None:
        target_ts = int(payload.timestamp)
        candidates = (
            db.query(Transaction)
            .filter(
                Transaction.user_id == current_user.id,
                Transaction.amount == amount,
                Transaction.txn_type == canonical_type,
                Transaction.timestamp_ms.is_not(None),
            )
            .all()
        )
        existing = next(
            (row for row in candidates if abs(int(row.timestamp_ms) - target_ts) < 5000),
            None,
        )
        if existing is not None:
            existing.bucket = bucket
            existing.category = sub_category
            if payload.reason:
                existing.note = payload.reason
            db.commit()
            db.refresh(existing)
            return SingleTransactionResponse(
                success=True,
                message="Transaction updated successfully",
                expense=serialize_transaction(existing),
            )

    ts_ms = int(payload.timestamp) if payload.timestamp is not None else int(datetime.now(timezone.utc).timestamp() * 1000)
    txn_date = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
    note = payload.reason or ("Credit alert received" if is_credit else f"{payload.bank} transaction")

    new_txn = Transaction(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        amount=amount,
        txn_type=canonical_type,
        bucket=bucket,
        category=sub_category,
        txn_date=txn_date,
        note=note,
        bank=payload.bank,
        timestamp_ms=ts_ms,
        source_type="api",
    )
    db.add(new_txn)
    db.commit()
    db.refresh(new_txn)

    return SingleTransactionResponse(
        success=True,
        message="Transaction added successfully",
        expense=serialize_transaction(new_txn),
    )
