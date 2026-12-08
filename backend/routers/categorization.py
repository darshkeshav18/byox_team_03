"""Category suggestions for the ledger (Workstream B, Phase 1A).

Read-only: suggestions are worked out from the merchant rules every time this
is called and nothing is saved. The browser applies a suggestion only when the
user confirms it, through the normal versioned ledger save.

The same call also lists the rows whose current category is the one the app
chooses automatically for that payment, so the ledger can mark them "Auto".
That is worked out from the stored bank message on the server; the message
itself is never returned.
"""

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Transaction, User
from backend.security import get_current_user
from backend.services.bank_parsers import parse_transaction_message
from backend.services.categorizer import categorize_by_rules, confident_category
from backend.services.constants import CATEGORIES_MAPPING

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


class SuggestionsResponse(BaseModel):
    suggestions: list[CategorySuggestion]
    autoCategorized: list[AutoCategorized] = []


def _auto_categorized(txn: Transaction) -> AutoCategorized | None:
    """Re-run the confident rules on the payee in the stored bank message.

    Nothing is stored about how a row got its category, so "Auto" means: this is
    a captured payment, nobody has changed it since it was stored (row_version
    is still 1) and its category equals the app's automatic choice. Any change
    the user saves, including confirming a suggestion, ends it for good.
    """
    if txn.txn_type != "debit" or txn.is_investment or not txn.raw_text or not txn.bank:
        return None
    if txn.row_version != 1:
        return None
    try:
        # The stored bank label is enough for the parser to pick the right bank format.
        parsed = parse_transaction_message(txn.bank, txn.bank, txn.raw_text)
        if parsed is None or parsed.type != "debit" or not parsed.reason:
            return None
        choice = confident_category(parsed.reason)
    except Exception as exc:  # noqa: BLE001 - the tag is an extra and must never break the ledger
        logger.warning("Auto-category check failed (%s)", type(exc).__name__)
        return None
    if choice is None or (choice.bucket, choice.category) != (txn.bucket, txn.category):
        return None
    return AutoCategorized(ledgerId=txn.ledger_id, bucket=txn.bucket, category=txn.category)


def _chosen_bucket(txn: Transaction) -> tuple[bool, str | None]:
    """Return (eligible, bucket the user already chose or None).

    Eligible rows are spending rows that still lack a real category: fully
    Uncategorized, or sitting in the catch-all "Other Needs / Other Wants /
    Other Savings" that a popup tap or the Uncategorized resolver assigns.
    """
    if txn.txn_type != "debit" or txn.is_investment:
        return False, None
    if txn.bucket in CATEGORIES_MAPPING:
        if txn.category in (UNCATEGORIZED, f"Other {txn.bucket}"):
            return True, txn.bucket
        return False, None
    if UNCATEGORIZED in (txn.bucket, txn.category):
        return True, None
    return False, None


@router.get("/suggestions", response_model=SuggestionsResponse)
def get_category_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuggestionsResponse:
    """Suggest categories for the signed-in user's rows that have none yet. Saves nothing."""
    rows = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.txn_type == "debit")
        .order_by(Transaction.id.asc())
        .all()
    )
    suggestions: list[CategorySuggestion] = []
    auto_categorized: list[AutoCategorized] = []
    for txn in rows:
        auto = _auto_categorized(txn)
        if auto is not None:
            auto_categorized.append(auto)
        eligible, user_bucket = _chosen_bucket(txn)
        if not eligible:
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
    return SuggestionsResponse(suggestions=suggestions, autoCategorized=auto_categorized)
