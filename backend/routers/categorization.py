"""Category suggestions and remembered merchant categories for the ledger (Workstream B).

GET /api/categorization/suggestions is read-only: everything in it is worked
out on each call and nothing is saved. The browser applies a suggestion only
when the user confirms it, through the normal versioned ledger save.

The same call also lists the rows whose current category is the one the app
chose automatically (the ledger marks them "Auto"), and the rows whose
merchant can be identified (the ledger offers "Remember for future payments"
on them). Both are worked out from the stored bank message on the server; the
message itself is never returned.

POST /api/categorization/remember saves the user's category for a merchant so
that later payments to it are filed the same way. It never changes a payment.
"""

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Transaction, User
from backend.security import ApiError, get_current_user
from backend.services.categorizer import categorize_by_rules, confident_category
from backend.services.categorizer.identity import merchant_identity
from backend.services.constants import CATEGORIES_MAPPING
from backend.services.merchant_memory import captured_payee, load_preferences, remember_category

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/categorization", tags=["categorization"])

UNCATEGORIZED = "Uncategorized"


class CategorySuggestion(BaseModel):
    """A suggested bucket and category for one ledger row."""

    ledgerId: str
    bucket: str
    category: str
    confidence: float
    reason: str
    source: str


class AutoCategorized(BaseModel):
    """A row whose current bucket and category are what the app picks automatically."""

    ledgerId: str
    bucket: str
    category: str


class Rememberable(BaseModel):
    """A row whose merchant can be identified, so its category can be remembered."""

    ledgerId: str
    merchant: str


class SuggestionsResponse(BaseModel):
    suggestions: list[CategorySuggestion]
    autoCategorized: list[AutoCategorized] = []
    rememberable: list[Rememberable] = []


class RememberRequest(BaseModel):
    ledgerId: str = Field(min_length=32, max_length=32)
    bucket: str = Field(min_length=1, max_length=32)
    category: str = Field(min_length=1, max_length=64)


class RememberResponse(BaseModel):
    remembered: bool
    merchant: str
    bucket: str
    category: str


def _chosen_bucket(txn: Transaction) -> tuple[bool, str | None]:
    """Return (eligible, bucket the user already chose or None).

    Eligible rows are spending rows that still lack a real category: fully
    Uncategorized, or sitting in the catch-all "Other Needs / Other Wants /
    Other Savings" that a popup tap or the Uncategorized resolver assigns.
    """
    if txn.kind == "transfer" or txn.bucket == "Transfer":
        return False, None
    if txn.txn_type != "debit" or txn.is_investment:
        return False, None
    if txn.bucket in CATEGORIES_MAPPING:
        if txn.category in (UNCATEGORIZED, f"Other {txn.bucket}"):
            return True, txn.bucket
        return False, None
    if UNCATEGORIZED in (txn.bucket, txn.category):
        return True, None
    return False, None


def _merchant_key(txn: Transaction) -> str | None:
    """The remembered-merchant key for a captured payment, or None when it cannot be identified."""
    if txn.is_investment:
        return None
    try:
        return merchant_identity(captured_payee(txn))
    except Exception as exc:  # noqa: BLE001 - an extra that must never break the ledger
        logger.warning("Merchant identity check failed (%s)", type(exc).__name__)
        return None


def _safe_preferences(db: Session, user_id: int) -> dict[str, tuple[str, str]]:
    try:
        return load_preferences(db, user_id)
    except Exception as exc:  # noqa: BLE001 - an extra that must never break the ledger
        db.rollback()
        logger.warning("Merchant memory could not be read (%s)", type(exc).__name__)
        return {}


def _auto_categorized(txn: Transaction, remembered: tuple[str, str] | None) -> AutoCategorized | None:
    """Is this row's category still the app's own automatic choice?

    Nothing is stored about how a row got its category, so "Auto" means: this is
    a captured payment, nobody has changed it since it was stored (row_version
    is still 1) and its category equals what the app picks for it: the user's
    remembered choice for the merchant, or else the confident rule. Any change
    the user saves, including confirming a suggestion, ends it for good.
    """
    if txn.txn_type != "debit" or txn.is_investment or not txn.raw_text or not txn.bank:
        return None
    if txn.row_version != 1:
        return None
    current = (txn.bucket, txn.category)
    if remembered is not None and remembered == current:
        return AutoCategorized(ledgerId=txn.ledger_id, bucket=txn.bucket, category=txn.category)
    try:
        choice = confident_category(captured_payee(txn))
    except Exception as exc:  # noqa: BLE001 - the tag is an extra and must never break the ledger
        logger.warning("Auto-category check failed (%s)", type(exc).__name__)
        return None
    if choice is None or (choice.bucket, choice.category) != current:
        return None
    return AutoCategorized(ledgerId=txn.ledger_id, bucket=txn.bucket, category=txn.category)


@router.get("/suggestions", response_model=SuggestionsResponse)
def get_category_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuggestionsResponse:
    """Suggest categories for the signed-in user's rows that have none yet. Saves nothing."""
    preferences = _safe_preferences(db, current_user.id)
    rows = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.txn_type == "debit")
        .order_by(Transaction.id.asc())
        .all()
    )
    suggestions: list[CategorySuggestion] = []
    auto_categorized: list[AutoCategorized] = []
    rememberable: list[Rememberable] = []
    for txn in rows:
        key = _merchant_key(txn)
        remembered = preferences.get(key) if key else None
        if key:
            rememberable.append(Rememberable(ledgerId=txn.ledger_id, merchant=key))
        auto = _auto_categorized(txn, remembered)
        if auto is not None:
            auto_categorized.append(auto)
        eligible, user_bucket = _chosen_bucket(txn)
        if not eligible:
            continue
        # A choice the user asked to remember for this merchant comes before the rules.
        # It is only offered here, never applied to a payment that already exists.
        if remembered is not None and (user_bucket is None or remembered[0] == user_bucket):
            if remembered != (txn.bucket, txn.category):
                suggestions.append(
                    CategorySuggestion(
                        ledgerId=txn.ledger_id,
                        bucket=remembered[0],
                        category=remembered[1],
                        confidence=1.0,
                        reason="You chose this category for this merchant before",
                        source="history",
                    )
                )
            continue
        # The payee parsed from the bank message is stored in the note.
        suggestion = categorize_by_rules(txn.note, txn_type="debit", user_bucket=user_bucket)
        if suggestion is None:
            continue
        suggestions.append(
            CategorySuggestion(
                ledgerId=txn.ledger_id,
                bucket=suggestion.bucket,
                category=suggestion.category,
                confidence=suggestion.confidence,
                reason=suggestion.reason,
                source=suggestion.source,
            )
        )
    return SuggestionsResponse(suggestions=suggestions, autoCategorized=auto_categorized, rememberable=rememberable)


@router.post("/remember", response_model=RememberResponse)
def remember_merchant_category(
    payload: RememberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RememberResponse:
    """Remember the category the user just saved on a payment, for later payments to the same merchant.

    The payment itself is not changed here: its category must already have been
    saved through the normal ledger save, and the request must name that saved
    bucket and category. The merchant is read from the payment on the server.
    """
    txn = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.ledger_id == payload.ledgerId)
        .first()
    )
    if txn is None:
        raise ApiError(404, "Transaction not found")
    if payload.bucket not in CATEGORIES_MAPPING or payload.category.strip().lower() == UNCATEGORIZED.lower():
        raise ApiError(400, "Choose Needs, Wants or Savings and a category before remembering it")
    if (txn.bucket, txn.category) != (payload.bucket, payload.category):
        raise ApiError(409, "Save the category on the transaction first, then try again")
    key = _merchant_key(txn)
    if key is None:
        raise ApiError(422, "This payment's merchant cannot be identified, so it cannot be remembered")

    bucket, category = txn.bucket, txn.category
    try:
        remember_category(db, current_user.id, key, bucket, category)
    except Exception as exc:  # noqa: BLE001 - for example the table is missing until the migration is run
        db.rollback()
        logger.warning("Merchant memory could not be saved (%s)", type(exc).__name__)
        raise ApiError(503, "Remembering categories is not available right now") from None
    return RememberResponse(remembered=True, merchant=key, bucket=bucket, category=category)
