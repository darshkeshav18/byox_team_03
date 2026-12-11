"""Consent-scoped keyword index over current, minimized ledger fields."""

import re
import unicodedata
from dataclasses import dataclass
from calendar import monthrange
from datetime import date

from sqlalchemy import and_, func, literal_column, or_, select, text
from sqlalchemy.orm import Session

from backend.models import Account, ChatConsent, ChatSearchDocument, ChatSearchProgress, Transaction, User
from backend.security import ApiError
from backend.services.chat.chat_logic import date_range, month_offset, redact, rupees

BATCH_SIZE = 50
MAX_RESULTS = 3


def keywords(value: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return tuple(re.findall(r"[^\W_]+", normalized))


@dataclass(frozen=True)
class SearchText:
    description: str
    merchant: str | None
    keywords: str


def _clean_note(note: str) -> str:
    note = " ".join(redact(note[:600]).split())
    # Reject notes that resemble pasted banking alerts or reference details.
    if re.search(
        r"(?i)\b(?:debited|credited|otp|account|balance|utr|rrn|ref(?:erence)?|iban|ifsc|a/c|acct)\b",
        note,
    ) or "[private" in note:
        return ""
    return note[:140]


def search_text(note: str, source: str | None, bucket: str, category: str) -> SearchText:
    # Android capture notes can contain parser-derived banking text. Only
    # browser-authored descriptions are eligible for indexing or merchant names.
    cleaned = _clean_note(note) if source == "web" else ""
    category_text = " · ".join(filter(None, (_clean_note(bucket), _clean_note(category))))
    description = " · ".join(filter(None, (cleaned, category_text)))[:200]
    match = re.fullmatch(r"(?i)(?:merchant|subscription):\s*(.{1,80})", cleaned)
    merchant = " ".join(keywords(match.group(1))) if match else None
    # Store padding so SQLite can match whole tokens with the same basic AND
    # semantics as PostgreSQL full text search.
    return SearchText(description, merchant or None, " " + " ".join(keywords(description)) + " ")


def lock_search_owner(db: Session, owner_id: int) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.rollback()
        db.execute(text("BEGIN IMMEDIATE"))
    else:
        db.execute(select(User.id).where(User.id == owner_id).with_for_update()).scalar_one()


def reconcile_batch(db: Session, owner_id: int, receipt: str) -> dict:
    """Reconcile the next batch using only committed ledger versions."""
    lock_search_owner(db, owner_id)
    consent = db.get(ChatConsent, owner_id, populate_existing=True)
    if consent is None or consent.receipt != receipt or not receipt.startswith("f-"):
        raise ApiError(403, "Confirm your consent before indexing your MoneyWise ledger")
    progress = db.get(ChatSearchProgress, owner_id)
    if progress is None:
        progress = ChatSearchProgress(user_id=owner_id, last_transaction_id=0)
        db.add(progress)

    doc = ChatSearchDocument
    ledger = Transaction
    stale = or_(
        doc.transaction_id.is_(None),
        doc.ledger_id != ledger.ledger_id,
        doc.source_version != ledger.row_version,
    )
    candidates = (
        select(
            ledger.id, ledger.ledger_id, ledger.row_version, ledger.note,
            ledger.source_type, ledger.bucket, ledger.category,
        )
        .outerjoin(doc, and_(doc.transaction_id == ledger.id, doc.user_id == ledger.user_id))
        .where(ledger.user_id == owner_id, stale)
        .order_by(ledger.id)
        .limit(BATCH_SIZE)
    )
    page = db.execute(candidates.where(ledger.id > progress.last_transaction_id)
                      .with_for_update(of=ledger)).all()
    if not page and progress.last_transaction_id:
        # Wrap to pick up edits to older rows and work missed between batches.
        progress.last_transaction_id = 0
        page = db.execute(candidates.with_for_update(of=ledger)).all()
    for row in page:
        cleaned = search_text(row.note, row.source_type, row.bucket, row.category)
        document = db.get(doc, row.id)
        if document is None:
            document = doc(transaction_id=row.id, user_id=owner_id)
            db.add(document)
        document.ledger_id = row.ledger_id
        document.source_version = row.row_version
        document.merchant = cleaned.merchant
        document.description = cleaned.description
        document.keywords = cleaned.keywords
    if page:
        progress.last_transaction_id = page[-1].id
    db.flush()
    pending = db.scalar(
        select(ledger.id)
        .outerjoin(doc, and_(doc.transaction_id == ledger.id, doc.user_id == ledger.user_id))
        .where(ledger.user_id == owner_id, stale).limit(1)
    ) is not None
    db.commit()
    return {"indexed": len(page), "pending": pending}


def search_ledger(db: Session, owner_id: int, receipt: str, query: str) -> list[dict]:
    terms = tuple(dict.fromkeys(keywords(query[:200])))
    if not terms or len(terms) > 12 or not receipt.startswith("f-"):
        return []
    doc = ChatSearchDocument
    ledger = Transaction
    stmt = (
        _current_documents(select(doc.ledger_id, doc.description, doc.merchant), owner_id, receipt)
        .order_by(ledger.txn_date.desc(), ledger.id.desc())
        .limit(MAX_RESULTS)
    )
    if db.get_bind().dialect.name == "postgresql":
        config = literal_column("'simple'")
        query_text = func.plainto_tsquery(config, " ".join(terms))
        stmt = stmt.where(func.to_tsvector(config, doc.keywords).bool_op("@@")(query_text))
    else:
        stmt = stmt.where(*(doc.keywords.contains(f" {term} ", autoescape=True) for term in terms))
    return [
        {"ledgerId": row.ledger_id, "description": row.description, "merchant": row.merchant}
        for row in db.execute(stmt)
    ]


def _current_documents(stmt, owner_id: int, receipt: str):
    doc, ledger = ChatSearchDocument, Transaction
    return (
        stmt.select_from(doc)
        .join(ChatConsent, and_(ChatConsent.user_id == doc.user_id, ChatConsent.receipt == receipt))
        .join(ledger, and_(
            ledger.id == doc.transaction_id, ledger.user_id == owner_id,
            ledger.ledger_id == doc.ledger_id, ledger.row_version == doc.source_version,
        ))
        .where(doc.user_id == owner_id)
    )


def merchant_spending(db: Session, owner_id: int, receipt: str, today: date, args: dict) -> str:
    label = " ".join(keywords(args["merchant"]))
    start, end = args["start"], args["end"]
    if start > end or end > today:
        return "Choose a valid range of past or current dates."
    if args["compare"] and start != today.replace(day=1):
        return "Try asking to compare this month with the same days last month."
    ledger = Transaction
    totals = _current_documents(select(func.count(), func.sum(ledger.amount)), owner_id, receipt).outerjoin(
        Account, Account.id == ledger.account_id,
    ).where(ChatSearchDocument.merchant == label, ledger.txn_type == "debit", ledger.kind == "expense",
            ledger.bucket != "Transfer", or_(ledger.account_id.is_(None),
                                             and_(Account.user_id == owner_id, Account.include_in_budget.is_(True))))
    count, amount = db.execute(totals.where(ledger.txn_date.between(start.isoformat(), end.isoformat()))).one()
    dates = date_range(start, end)
    if not count:
        return (
            f"No indexed payments with that exact merchant label for {dates}. "
            "Check the merchant label in your ledger, or try again after the index catches up."
        )
    coverage = " This includes only indexed payments with that exact merchant label."
    payment_label = "payment" if count == 1 else "payments"
    current = f"For {dates}, {count} matching {payment_label} totaled {rupees(amount)}."
    if not args["compare"]:
        return current + coverage
    previous_start = month_offset(start, -1)
    previous_end = previous_start.replace(day=min(end.day, monthrange(previous_start.year, previous_start.month)[1]))
    previous_count, previous_amount = db.execute(
        totals.where(ledger.txn_date.between(previous_start.isoformat(), previous_end.isoformat()))
    ).one()
    prior = date_range(previous_start, previous_end)
    if not previous_count:
        return current + f" No indexed matches for {prior}." + coverage
    delta = round(amount - previous_amount, 2)
    change = f" ({delta / previous_amount:+.0%})" if previous_amount else ""
    return current + f" For {prior}, {previous_count} totaled {rupees(previous_amount)}. Change: {rupees(delta)}{change}." + coverage
