"""Per-user remembered merchant categories (Workstream B, funnel step 2).

When the user asks MoneyWise to remember a category for a merchant, later
payments to the same merchant are filed the same way. Preferences belong to
one user and are never shared.
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import MerchantPreference, Transaction
from backend.services.bank_parsers import parse_transaction_message
from backend.services.categorizer.identity import merchant_identity


def captured_payee(txn: Transaction) -> str | None:
    """The payee named in the stored bank message of a captured debit, or None.

    The stored bank label is enough for the parser to pick the right bank format.
    The user-editable note is deliberately not used.
    """
    if txn.txn_type != "debit" or not txn.raw_text or not txn.bank:
        return None
    parsed = parse_transaction_message(txn.bank, txn.bank, txn.raw_text)
    if parsed is None or parsed.type != "debit" or not parsed.reason:
        return None
    return parsed.reason


def load_preferences(db: Session, user_id: int) -> dict[str, tuple[str, str]]:
    """All of one user's remembered categories as {merchant key: (bucket, category)}."""
    rows = db.query(MerchantPreference).filter(MerchantPreference.user_id == user_id).all()
    return {row.merchant_key: (row.bucket, row.category) for row in rows}


def remembered_category(db: Session, user_id: int, merchant_text: str | None) -> tuple[str, str] | None:
    """The (bucket, category) this user asked to remember for this merchant, or None."""
    key = merchant_identity(merchant_text)
    if key is None:
        return None
    row = (
        db.query(MerchantPreference)
        .filter(MerchantPreference.user_id == user_id, MerchantPreference.merchant_key == key)
        .first()
    )
    return (row.bucket, row.category) if row is not None else None


def remember_category(db: Session, user_id: int, merchant_key: str, bucket: str, category: str) -> None:
    """Save or update this user's category for a merchant. Past payments are not touched."""

    def _update_existing() -> bool:
        row = (
            db.query(MerchantPreference)
            .filter(MerchantPreference.user_id == user_id, MerchantPreference.merchant_key == merchant_key)
            .first()
        )
        if row is None:
            return False
        row.bucket = bucket
        row.category = category
        db.commit()
        return True

    if _update_existing():
        return
    try:
        db.add(MerchantPreference(user_id=user_id, merchant_key=merchant_key, bucket=bucket, category=category))
        db.commit()
    except IntegrityError:
        # Two saves for the same merchant at the same moment: the other one created the row first.
        db.rollback()
        _update_existing()
