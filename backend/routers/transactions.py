"""Single transaction endpoint (/api/transaction/add) with 5-second dedupe."""

import math
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Account, Transaction, User
from backend.routers.user_data import serialize_transaction
from backend.schemas import (
    ConfirmTransferRequest,
    FlipTransactionKindRequest,
    SingleTransactionRequest,
    SingleTransactionResponse,
)
from backend.security import ApiError, get_current_user

router = APIRouter(prefix="/api/transaction", tags=["transactions"])
ledger_ops_router = APIRouter(prefix="/api/transactions", tags=["transactions"])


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
    if not math.isfinite(amount) or amount <= 0:
        raise ApiError(400, "Amount must be a finite number greater than zero")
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
    raw_note = payload.reason or ("Credit alert received" if is_credit else f"{payload.bank} transaction")
    note = str(raw_note)[:500]

    new_txn = Transaction(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        amount=amount,
        txn_type=canonical_type,
        kind="income" if is_credit else "expense",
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


@ledger_ops_router.patch("/{ledger_id}/kind")
def flip_transaction_kind(
    ledger_id: str,
    payload: FlipTransactionKindRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Flip an existing transaction between transfer and expense/income cleanly (version-checked)."""
    row = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.ledger_id == ledger_id)
        .first()
    )
    if row is None:
        raise ApiError(404, "Transaction not found")
    if row.row_version != payload.rowVersion:
        raise ApiError(409, "Your ledger has changed. Please refresh and try again.")

    if payload.kind == "transfer":
        row.kind = "transfer"
        row.bucket = "Transfer"
        row.category = payload.category or "Credit Card Payment"
        row.suggested_transfer_pair_id = None
    else:
        old_pair = row.transfer_pair_id
        row.transfer_pair_id = None
        row.suggested_transfer_pair_id = None
        if old_pair:
            # Keep sibling coherent cleanly by clearing stale pair link on companion side
            (
                db.query(Transaction)
                .filter(Transaction.user_id == current_user.id, Transaction.transfer_pair_id == old_pair, Transaction.id != row.id)
                .update({"transfer_pair_id": None}, synchronize_session=False)
            )
        row.kind = payload.kind
        default_bucket = "Savings" if payload.kind == "income" else "Wants"
        default_cat = "Other Income" if payload.kind == "income" else "Other Wants"
        row.bucket = payload.bucket or (row.bucket if row.bucket not in ("Transfer", "") else default_bucket)
        row.category = payload.category or (row.category if row.category not in ("Credit Card Payment", "Transfer", "") else default_cat)

    db.commit()
    db.refresh(row)
    acct = db.query(Account).filter(Account.id == row.account_id).first() if row.account_id else None
    return {"success": True, "expense": serialize_transaction(row, acct)}


@ledger_ops_router.post("/transfers/confirm")
def confirm_suggested_transfer(
    payload: ConfirmTransferRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Confirm an uncertain suggested own-account transfer pair as linked Transfer rows."""
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            Transaction.suggested_transfer_pair_id == payload.suggestedPairId,
        )
        .all()
    )
    if not rows:
        raise ApiError(404, "Suggested transfer pair not found")
    pair_id = f"pair-{secrets.token_hex(6)}"
    for r in rows:
        r.kind = "transfer"
        r.bucket = "Transfer"
        r.category = "Transfer"
        r.transfer_pair_id = pair_id
        r.suggested_transfer_pair_id = None
    db.commit()
    return {"success": True, "transferPairId": pair_id, "updated": len(rows)}


@ledger_ops_router.post("/transfers/dismiss")
def dismiss_suggested_transfer(
    payload: ConfirmTransferRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Dismiss a suggested transfer pair so both rows stay normal expense/income."""
    updated = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            Transaction.suggested_transfer_pair_id == payload.suggestedPairId,
        )
        .update({"suggested_transfer_pair_id": None}, synchronize_session=False)
    )
    db.commit()
    return {"success": True, "dismissed": updated}
