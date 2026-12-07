"""Category suggestions for the ledger (Workstream B, Phase 1A).

Read-only: suggestions are worked out from the merchant rules every time this
is called and nothing is saved. The browser applies a suggestion only when the
user confirms it, through the normal versioned ledger save.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Transaction, User
from backend.security import get_current_user
from backend.services.categorizer import categorize_by_rules
from backend.services.constants import CATEGORIES_MAPPING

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


class SuggestionsResponse(BaseModel):
    suggestions: list[CategorySuggestion]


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
    for txn in rows:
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
    return SuggestionsResponse(suggestions=suggestions)
