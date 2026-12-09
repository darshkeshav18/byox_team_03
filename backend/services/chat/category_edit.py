"""Prepare and apply a single owner-scoped, explicitly confirmed ledger update."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.models import ChatCategoryAction, Transaction
from backend.routers.user_data import apply_versioned_ledger_fields
from backend.security import ApiError
from backend.services.chat.category_matching import BUCKETS, EditQuery, merchant_label, parse_edit, search_my_transactions
from backend.services.constants import CATEGORIES_MAPPING


UNAVAILABLE = "That category edit is unavailable. Ask for a new preview."
NO_PENDING = "Which expense should I move? Ask for a new preview before confirming."
ACTIVE = ("candidate", "pending")


def clear_pending(db: Session, owner_id: int) -> None:
    db.execute(delete(ChatCategoryAction).where(
        ChatCategoryAction.user_id == owner_id, ChatCategoryAction.status.in_(ACTIVE),
    ))


def _receipt_hash(receipt: str) -> str:
    return sha256(receipt.encode()).hexdigest()


def _offer(db: Session, row: Transaction, target: str, receipt: str, status: str) -> dict:
    now = datetime.now(timezone.utc)
    category = row.category if row.category in CATEGORIES_MAPPING[target] else CATEGORIES_MAPPING[target][-1]
    action = ChatCategoryAction(
        action_id=uuid4().hex, user_id=row.user_id, ledger_id=row.ledger_id, row_version=row.row_version,
        receipt_hash=_receipt_hash(receipt), old_bucket=row.bucket, old_category=row.category,
        new_bucket=target, new_category=category, source="chat", status=status, created_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    db.add(action)
    return {
        "actionId": action.action_id, "ledgerId": row.ledger_id, "merchant": merchant_label(row) or "Unknown merchant",
        "amount": row.amount, "date": row.txn_date, "oldBucket": row.bucket, "oldCategory": row.category,
        "newBucket": target, "newCategory": category, "usesDefault": row.category != category,
    }


def _preview(db: Session, row: Transaction, target: str, receipt: str, reply: str) -> dict:
    if row.bucket == target:
        return {"reply": f"This expense is already in {target}. No change was needed."}
    item = _offer(db, row, target, receipt, "pending")
    return {"reply": reply, "edit": {"kind": "preview", "items": [item]}, "editReference": item["actionId"]}


def begin_edit(db: Session, owner_id: int, receipt: str, query: EditQuery | str) -> dict:
    clear_pending(db, owner_id)
    if isinstance(query, str):
        return {"reply": query}
    rows = search_my_transactions(db, owner_id, query)
    if not rows:
        return {"reply": "I found no matching expense. Try another merchant, amount, or date."}
    if len(rows) == 1:
        return _preview(db, rows[0], query.target, receipt, "Review the category change before confirming.")
    candidates = [_offer(db, row, query.target, receipt, "candidate") for row in rows]
    return {"reply": "Several expenses match. Choose one to preview.", "edit": {"kind": "choose", "items": candidates},
            "editReference": candidates[0]["actionId"]}


def _owned_action(db, owner_id, receipt, action_id):
    return db.scalar(select(ChatCategoryAction).where(
        ChatCategoryAction.user_id == owner_id, ChatCategoryAction.action_id == action_id,
        ChatCategoryAction.receipt_hash == _receipt_hash(receipt),
    ))


def select_candidate(db, owner_id, receipt, action_id, ordinal):
    candidates = list(db.scalars(select(ChatCategoryAction).where(
        ChatCategoryAction.user_id == owner_id, ChatCategoryAction.status == "candidate",
        ChatCategoryAction.receipt_hash == _receipt_hash(receipt),
    ).order_by(ChatCategoryAction.created_at, ChatCategoryAction.action_id).limit(5)))
    if not candidates or candidates[0].action_id != action_id or ordinal > len(candidates):
        return {"reply": "Choose a transaction from the current list, or give me another detail."}
    selected = candidates[ordinal - 1]
    return resolve_action(db, owner_id, receipt, selected.ledger_id, selected.action_id, "select")


def preview_reference(db, owner_id, receipt, action_id, message, today, *, backwards=False):
    action = _owned_action(db, owner_id, receipt, action_id)
    if action is None or action.status not in ("applied", "pending"):
        return {"reply": NO_PENDING}
    query = parse_edit(message, today, action.old_bucket if backwards else None, allow_reference=True)
    if isinstance(query, str):
        return {"reply": query}
    if query.merchant or query.amount is not None or query.start or query.source or query.category:
        return {"reply": "Give the new bucket for this expense, or describe a different expense to search again."}
    row = db.scalar(select(Transaction).where(
        Transaction.user_id == owner_id, Transaction.ledger_id == action.ledger_id,
        Transaction.txn_type == "debit", Transaction.is_investment.is_(False),
        Transaction.row_version == action.row_version + int(action.status == "applied"),
    ))
    clear_pending(db, owner_id)
    if row is None:
        return {"reply": "That expense changed or is no longer available. Describe it again for a fresh preview."}
    return _preview(db, row, query.target, receipt, "Review the category change before confirming.")


def typed_confirmation(db: Session, owner_id: int, receipt: str, action_id: str | None) -> dict:
    pending = list(db.scalars(select(ChatCategoryAction).where(
        ChatCategoryAction.user_id == owner_id, ChatCategoryAction.status == "pending",
    ).limit(2)))
    if len(pending) != 1 or pending[0].action_id != action_id:
        clear_pending(db, owner_id)
        return {"reply": NO_PENDING}
    return resolve_action(db, owner_id, receipt, pending[0].ledger_id, action_id, "confirm")


def resolve_action(db: Session, owner_id: int, receipt: str, ledger_id: str, action_id: str, operation: str) -> dict:
    action = db.scalar(select(ChatCategoryAction).where(
        ChatCategoryAction.user_id == owner_id, ChatCategoryAction.ledger_id == ledger_id,
        ChatCategoryAction.action_id == action_id, ChatCategoryAction.receipt_hash == _receipt_hash(receipt),
    ))
    if action is None or action.new_bucket not in BUCKETS:
        raise ApiError(404, UNAVAILABLE)
    if action.status == "applied" and operation == "confirm":
        return _success(action)
    if action.status not in ACTIVE:
        raise ApiError(404, UNAVAILABLE)
    if operation == "cancel":
        clear_pending(db, owner_id)
        return {"reply": "Cancelled. No expense was changed."}
    if (action.status, operation) not in {("candidate", "select"), ("pending", "confirm")}:
        raise ApiError(404, UNAVAILABLE)

    row = db.scalar(select(Transaction).where(
        Transaction.user_id == owner_id, Transaction.ledger_id == ledger_id,
        Transaction.txn_type == "debit", Transaction.is_investment.is_(False),
    ).with_for_update())
    target = action.new_bucket
    if row is None:
        clear_pending(db, owner_id)
        return {"reply": "That expense is no longer available. Ask for a new match."}
    now = datetime.now(timezone.utc)
    expires_at = action.expires_at
    expired = now >= (expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc))
    stale = row.row_version != action.row_version
    if operation == "select" or expired or stale:
        clear_pending(db, owner_id)
        message = "Review the category change before confirming."
        if expired or stale:
            message = "The preview expired or the expense changed. Review the latest details and confirm again."
        return _preview(db, row, target, receipt, message)

    # Both rows commit together. The ORM uses the ledger version in its UPDATE.
    apply_versioned_ledger_fields(row, action.row_version, {"bucket": target, "category": action.new_category})
    action.status = "applied"
    action.applied_at = now
    return _success(action)


def _success(action: ChatCategoryAction) -> dict:
    return {
        "reply": f"Category change saved. The expense moved from {action.old_bucket} to {action.new_bucket}.",
        "editApplied": True,
        "editReference": action.action_id,
    }
