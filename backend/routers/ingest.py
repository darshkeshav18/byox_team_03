"""Authoritative mobile capture ingestion endpoint (POST /api/ingest)."""

import logging
import secrets
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import CaptureAlias, Transaction, User, UserPreferences, UserProfile
from backend.routers.transactions import _map_bucket_and_category
from backend.routers.user_data import serialize_transaction
from backend.schemas import IngestRequest
from backend.security import get_current_user
from backend.services.bank_parsers import parse_transaction_message, resolve_bank_label
from backend.services.budget_503020 import effective_income, get_current_month_expenses, js_round
from backend.services.categorizer import confident_category
from backend.services.merchant_memory import remembered_category

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["ingest"])


class SavingsWarningPayload(BaseModel):
    """Payload instructing Android SyncWorker to dispatch SMS + system notification."""

    triggered: bool = True
    phone_number: str
    remaining_balance: int
    savings_target: int
    sms_message: str
    notification_title: str
    notification_body: str


class IngestResponse(BaseModel):
    """Deterministic response returned to the slim Android capture client."""

    status: Literal["stored", "duplicate", "ignored"]
    id: str | None = None
    deduplicated_by: Literal["capture_id", "5s_window"] | None = None
    action: Literal["needs_categorization", "auto_filed", "duplicate", "ignored"]
    amount: float | None = None
    type: Literal["debit", "credit"] | None = None
    bucket: str | None = None
    category: str | None = None
    reason: str | None = None
    bank: str | None = None
    availableBalance: float | None = None
    savings_warning: SavingsWarningPayload | None = None


def _remembered(db: Session, user_id: int, merchant_text: str | None) -> tuple[str, str] | None:
    """The category this user asked MoneyWise to remember for this merchant, or None.

    Runs inside a savepoint so that a failure here (for example the table not
    existing yet) cannot damage the capture being saved.
    """
    try:
        with db.begin_nested():
            return remembered_category(db, user_id, merchant_text)
    except Exception as exc:  # noqa: BLE001 - capture must never fail because of categorization
        logger.warning("Merchant memory lookup failed (%s); continuing without it", type(exc).__name__)
        return None


def _auto_category(
    merchant_text: str | None,
    user_bucket: str | None = None,
    remembered: tuple[str, str] | None = None,
) -> tuple[str, str] | None:
    """Bucket and category to file a payment under automatically, or None.

    Order: the user's remembered choice for this merchant, then the confident
    rules. A bucket the user tapped for this payment is never changed: a
    remembered choice or rule from another bucket is simply not used.

    Categorization is an extra: any error here means "no automatic category",
    so a capture is always saved. Only the error type is logged, never the text.
    """
    if remembered is not None and (user_bucket is None or remembered[0] == user_bucket):
        return remembered
    try:
        suggestion = confident_category(merchant_text, user_bucket=user_bucket)
    except Exception as exc:  # noqa: BLE001 - capture must never fail because of categorization
        logger.warning("Categorizer failed (%s); capture saved without an automatic category", type(exc).__name__)
        return None
    if suggestion is None or (user_bucket is not None and suggestion.bucket != user_bucket):
        return None
    return suggestion.bucket, suggestion.category


def _apply_late_category(db: Session, txn: Transaction, requested_category: str | None) -> bool:
    """Apply a popup tap that arrives after the capture was stored.

    The tap is applied when the row is still Uncategorized, or when nobody has
    touched the row since the server categorized it automatically (row_version
    is still 1). A row the user already tapped or edited is never changed.
    The tapped bucket is kept; a confident rule may pick the category inside it.
    """
    if not requested_category or not requested_category.strip():
        return False
    if requested_category.strip().lower() == "uncategorized":
        return False
    still_uncategorized = txn.bucket == "Uncategorized" or txn.category == "Uncategorized"
    untouched_since_capture = txn.txn_type == "debit" and txn.row_version == 1
    if not still_uncategorized and not untouched_since_capture:
        return False

    bucket, sub_category, _ = _map_bucket_and_category(txn.txn_type, requested_category)
    if not still_uncategorized and bucket == txn.bucket:
        return False  # the tap agrees with the automatic bucket: keep its more specific category
    if txn.txn_type == "debit":
        auto = _auto_category(txn.note, user_bucket=bucket, remembered=_remembered(db, txn.user_id, txn.note))
        if auto is not None:
            sub_category = auto[1]
    txn.bucket = bucket
    txn.category = sub_category
    return True


def _build_response_from_txn(
    txn: Transaction,
    *,
    status: Literal["stored", "duplicate"],
    deduplicated_by: Literal["capture_id", "5s_window"] | None,
    action: Literal["needs_categorization", "auto_filed", "duplicate"],
    savings_warning: SavingsWarningPayload | None = None,
) -> IngestResponse:
    return IngestResponse(
        status=status,
        id=txn.external_id,
        deduplicated_by=deduplicated_by,
        action=action,
        amount=txn.amount,
        type="credit" if txn.txn_type == "credit" else "debit",
        bucket=txn.bucket,
        category=txn.category,
        reason=txn.note or None,
        bank=txn.bank,
        availableBalance=txn.available_balance,
        savings_warning=savings_warning,
    )


def _evaluate_savings_warning(db: Session, user: User, capture_dt: datetime) -> SavingsWarningPayload | None:
    """Check whether (base_income + credits) - debits fell below savings target for capture month."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
    if profile is None or prefs is None or not prefs.phone_number.strip():
        return None
    if profile.income <= 0 or profile.savings_split <= 0:
        return None

    month_key = capture_dt.strftime("%Y-%m")
    if prefs.last_warned_month == month_key:
        return None

    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    exp_dicts = [serialize_transaction(t).model_dump() for t in txns]
    ref_date = capture_dt.date()

    eff_inc = effective_income(profile.income, exp_dicts, reference_date=ref_date)
    savings_target = js_round(eff_inc * (profile.savings_split / 100.0))
    if savings_target <= 0:
        return None

    month_debits = sum(
        float(x.get("amount") or 0)
        for x in get_current_month_expenses(exp_dicts, reference_date=ref_date)
    )
    remaining_balance = js_round(eff_inc - month_debits)
    if remaining_balance >= savings_target:
        return None

    prefs.last_warned_month = month_key
    db.commit()

    return SavingsWarningPayload(
        triggered=True,
        phone_number=prefs.phone_number.strip(),
        remaining_balance=remaining_balance,
        savings_target=savings_target,
        sms_message=(
            f"MoneyWise Alert: Your remaining balance (₹{remaining_balance}) has fallen below "
            f"your monthly savings threshold (₹{savings_target}). Please manage your spends!"
        ),
        notification_title="⚠️ MoneyWise Savings Warning",
        notification_body=(
            f"Your balance (₹{remaining_balance}) has fallen below your savings threshold "
            f"(₹{savings_target}). Please manage your spends!"
        ),
    )


def _resolve_existing_by_capture_id(db: Session, user_id: int, capture_id: str) -> Transaction | None:
    """Find surviving Transaction via CaptureAlias or direct Transaction.capture_id."""
    alias = (
        db.query(CaptureAlias)
        .filter(CaptureAlias.user_id == user_id, CaptureAlias.capture_id == capture_id)
        .first()
    )
    if alias is not None:
        return db.query(Transaction).filter(Transaction.id == alias.transaction_id).first()
    return (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.capture_id == capture_id)
        .first()
    )


@router.post("/ingest", response_model=IngestResponse)
def ingest_raw_capture(
    payload: IngestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IngestResponse:
    """Parse raw SMS/notification text, enforce two-stage dedupe, and store transaction."""
    # Stage 1: Idempotent capture_id lookup (covers original and 5s-absorbed retries)
    existing_by_cid = _resolve_existing_by_capture_id(db, current_user.id, payload.capture_id)
    if existing_by_cid is not None:
        if _apply_late_category(db, existing_by_cid, payload.category):
            db.commit()
            db.refresh(existing_by_cid)
        return _build_response_from_txn(
            existing_by_cid,
            status="duplicate",
            deduplicated_by="capture_id",
            action="duplicate",
        )

    # Authoritative server-side parsing
    resolved = resolve_bank_label(payload.source_type, payload.sender_or_package)
    if resolved is None:
        return IngestResponse(status="ignored", action="ignored")

    pkg_hint, bank_label = resolved
    parsed = parse_transaction_message(pkg_hint, bank_label, payload.raw_text)
    if parsed is None:
        return IngestResponse(status="ignored", action="ignored")

    # Stage 2: Client capture-timestamp 5-second window dedupe (same user, amount, txn_type)
    target_ts = int(payload.timestamp)
    candidates = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            Transaction.amount == parsed.amount,
            Transaction.txn_type == parsed.type,
            Transaction.timestamp_ms.is_not(None),
        )
        .all()
    )
    existing_5s = next(
        (row for row in candidates if abs(int(row.timestamp_ms) - target_ts) < 5000),
        None,
    )
    if existing_5s is not None:
        surviving_db_id = existing_5s.id
        try:
            # Applied before the alias is added, so the memory lookup runs with nothing waiting to be written.
            _apply_late_category(db, existing_5s, payload.category)
            db.add(
                CaptureAlias(
                    user_id=current_user.id,
                    capture_id=payload.capture_id,
                    transaction_id=surviving_db_id,
                )
            )
            db.commit()
            db.refresh(existing_5s)
            return _build_response_from_txn(
                existing_5s,
                status="duplicate",
                deduplicated_by="5s_window",
                action="duplicate",
            )
        except IntegrityError:
            db.rollback()
            raced = (
                _resolve_existing_by_capture_id(db, current_user.id, payload.capture_id)
                or db.query(Transaction).filter(Transaction.id == surviving_db_id).one()
            )
            if _apply_late_category(db, raced, payload.category):
                db.commit()
                db.refresh(raced)
            return _build_response_from_txn(
                raced,
                status="duplicate",
                deduplicated_by="capture_id",
                action="duplicate",
            )

    # Determine bucket, category, and action for new transaction
    if parsed.type == "credit" or parsed.auto_skip:
        bucket = "Savings"
        category = "Other Income"
        action: Literal["needs_categorization", "auto_filed"] = "auto_filed"
    elif payload.category and payload.category.strip() and payload.category.strip().lower() != "uncategorized":
        # The user tapped a bucket in the popup: keep it. A remembered choice or a confident rule
        # may pick the category inside it.
        bucket, category, _ = _map_bucket_and_category("debit", payload.category)
        remembered = _remembered(db, current_user.id, parsed.reason)
        auto = _auto_category(parsed.reason, user_bucket=bucket, remembered=remembered)
        if auto is not None:
            category = auto[1]
        action = "auto_filed"
    else:
        # No tap: the user's remembered choice for this merchant first, then the confident rules.
        auto = _auto_category(parsed.reason, remembered=_remembered(db, current_user.id, parsed.reason))
        if auto is not None:
            bucket, category = auto
            action = "auto_filed"
        else:
            bucket = "Uncategorized"
            category = "Uncategorized"
            action = "needs_categorization"

    capture_dt = datetime.fromtimestamp(target_ts / 1000.0, tz=timezone.utc)
    txn_date = capture_dt.strftime("%Y-%m-%d")
    dedupe_key = f"{parsed.amount}-{parsed.type}-{target_ts // 5000}"

    new_txn = Transaction(
        external_id=secrets.token_hex(4),
        user_id=current_user.id,
        amount=parsed.amount,
        txn_type=parsed.type,
        bucket=bucket,
        category=category,
        txn_date=txn_date,
        note=parsed.reason or ("Credit alert received" if parsed.type == "credit" else f"{parsed.bank} transaction"),
        bank=parsed.bank,
        available_balance=parsed.available_balance,
        source_type=payload.source_type,
        raw_text=payload.raw_text,
        capture_id=payload.capture_id,
        dedupe_key=dedupe_key,
        timestamp_ms=target_ts,
    )

    try:
        db.add(new_txn)
        db.flush()
        db.add(
            CaptureAlias(
                user_id=current_user.id,
                capture_id=payload.capture_id,
                transaction_id=new_txn.id,
            )
        )
        db.commit()
        db.refresh(new_txn)
    except IntegrityError:
        db.rollback()
        raced_txn = _resolve_existing_by_capture_id(db, current_user.id, payload.capture_id)
        if raced_txn is None:
            raise
        if _apply_late_category(db, raced_txn, payload.category):
            db.commit()
            db.refresh(raced_txn)
        return _build_response_from_txn(
            raced_txn,
            status="duplicate",
            deduplicated_by="capture_id",
            action="duplicate",
        )

    savings_warning = None
    if new_txn.txn_type == "debit":
        savings_warning = _evaluate_savings_warning(db, current_user, capture_dt)

    return _build_response_from_txn(
        new_txn,
        status="stored",
        deduplicated_by=None,
        action=action,
        savings_warning=savings_warning,
    )
