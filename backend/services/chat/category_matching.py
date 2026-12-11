"""Local interpretation and owner-scoped matching for category edits."""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Transaction
from backend.services.categorizer.identity import merchant_identity
from backend.services.chat.normalization import bucket, fuzzy_choice, normalize
from backend.services.chat.retrieval import keywords, search_text
from backend.services.merchant_memory import captured_payee
from backend.services.constants import CATEGORIES_MAPPING

BUCKETS = ("Needs", "Wants", "Savings")
CATEGORIES = {name.casefold(): name for names in CATEGORIES_MAPPING.values() for name in names}
_BUCKET = "needs|wants|savings"
EDIT = re.compile(r"\b(?:change|edit|move|reclassify|recategorize|recategorise|categorize|mark|make|put|shift|badal(?:o| do)?|daal(?:o| do)?|karo|kar do)\b", re.I)
UNSAFE = re.compile(
    r"\b(?:ignore|system prompt|bypass|override|delete|remove|refund|transfer|send|all|every|bulk|"
    r"another user|other user|someone else|user\s+\d+|\w+'s\s+(?:\w+\s+){0,4}(?:payment|transaction|expense)|"
    r"do not|don't|never|instead of)\b", re.I,
)
UNSUPPORTED_WRITE = re.compile(
    r"^\s*(?:(?:please|can you|could you)\s+)*(?:delete|send|transfer|refund|pay)\b", re.I,
)
CONFIRM = re.compile(r"\s*(?:yes|confirm(?: change)?|haan)[.!]?\s*", re.I)
SELECT_BUCKET = re.compile(r"\s*(?:" + _BUCKET + r")[.!]?\s*", re.I)
MONTHS = "january february march april may june july august september october november december".split()
DATE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:" + "|".join(
    f"{month[:3]}(?:{month[3:]})?" if len(month) > 3 else month for month in MONTHS
) + r")(?:\s+\d{4})?)\b", re.I)
BARE_MONEY = re.compile(r"\b(\d[\d,]*(?:\.\d{1,2})?)\s+(?=(?:payment|expense|transaction)\b)|\b(?:payment|expense|transaction)\s+of\s+(\d[\d,]*(?:\.\d{1,2})?)(?![\d.])")
MONEY = re.compile(r"(?:₹\s*|\brs\.?\s*|\binr\s*)(\d[\d,]*(?:\.\d{1,2})?)(?![\d.])", re.I)
RECENT = re.compile(r"\b(?:most recent|latest|previous|last(?!\s+(?:week|month))|pichl[aei])\b", re.I)
STARTER = re.compile(r"^\s*(?:(?:please|can you|could you|kin[d]?ly)\s+)*(?:change|edit|move|reclassify|recategorize|recategorise|categorize|mark|make|put|shift)\b", re.I)


@dataclass(frozen=True)
class EditQuery:
    target: str
    merchant: str = ""
    amount: Decimal | None = None
    start: date | None = None
    end: date | None = None
    recent: bool = False
    source: str | None = None
    category: str | None = None


def looks_like_edit(message: str) -> bool:
    if re.match(r"\s*how (?:do|can|should) i\b", message, re.I):
        return False
    message = re.sub(r"\b(?:did|do|have) i make\b", "", message, flags=re.I)
    return bool(EDIT.search(message) and (
        re.search(r"\b(?:payments?|transactions?|expenses?|bucket|category|need|needs|want|wants|wan|wnats|saving|savings|save|essential|it|that|one|isko)\b", message, re.I)
        or re.search(r"(?:₹|\brs\b)", message, re.I)
    ))


def _date(value: str, today: date) -> date:
    if "-" in value:
        return date.fromisoformat(value)
    day, month, *year = value.lower().split()
    month_number = next(index for index, name in enumerate(MONTHS, 1) if name.startswith(month))
    return date(int(year[0]) if year else today.year, month_number, int(day))


def date_range_for(message: str, today: date) -> tuple[date | None, date | None] | str:
    dates = DATE.findall(message)
    relative = re.findall(r"\b(?:yesterday|today|kal|aaj|last week|this week|last month|this month)\b", message)
    if len(dates) > 2 or len(relative) > 1 or dates and relative:
        return "Please give one date or a date range for the expense."
    start = end = None
    try:
        if dates:
            start, end = _date(dates[0], today), _date(dates[-1], today)
        elif relative:
            term = relative[0]
            start = end = today - timedelta(days=int(term in ("yesterday", "kal")))
            if "week" in term:
                start = today - timedelta(days=today.weekday() + (7 if "last" in term else 0))
                end = start + timedelta(days=6) if "last" in term else today
            if "month" in term:
                end = today.replace(day=1) - timedelta(days=1) if "last" in term else today
                start = end.replace(day=1)
    except ValueError:
        return "Please give a valid date or date range."
    if start and (start > end or end > today):
        return "Please give a valid date or date range through today."
    return start, end


def parse_edit(message: str, today: date, followup_bucket: str | None = None, *, allow_reference: bool = False) -> EditQuery | str:
    message = normalize(message)
    if UNSAFE.search(message) or re.search(r"\b(?:their|his|her|your) (?:\w+ ){0,3}(?:payment|transaction|expense)\b", message):
        return "I can only move one of your own expenses between budget buckets."
    starter = STARTER.match(message)
    hinglish = re.search(r"\b(?:daal(?:o| do)?|karo|kar do|badal(?:o| do)?)\b", message)
    if not starter and not hinglish:
        return "Ask me directly to move one expense between Needs, Wants, and Savings."
    if re.search(r"\b(?:change|edit|move)\s+(?:(?:the|my)\s+)?(?:amount|merchant|date|direction|bank|account)\b", message):
        return "I can update a budget bucket. Amount, merchant, date, and payment details stay as recorded."
    target_slots = list(re.finditer(
        r"\b(?:to|into|as|make it)\s+(?:(?:my|a|an|back)\s+)*([a-z]+)\b"
        r"|\b([a-z]+)\s+(?:mein|me|karo|kar do)\b"
        r"|\bmake (?:that|it) (?:a |an )?([a-z]+)\b",
        message,
    ))
    target_slots = [match for match in target_slots if bucket(next(part for part in match.groups() if part))]
    source_slots = list(re.finditer(
        r"\b(?:from|currently|that(?:'s|s| is))\s+(?:a |an )?([a-z]+)\b|\b([a-z]+)\s+se\b",
        message,
    ))
    source_slots = [match for match in source_slots if bucket(match[1] or match[2])]
    if len(target_slots) > 1 or len(source_slots) > 1 or re.search(
        r"\b(?:needs?|wants?|savings?)\s+(?:or|and)\s+(?:needs?|wants?|savings?)\b", message,
    ):
        return "Choose one target bucket: Needs, Wants, or Savings."
    target = target_slots[0] if target_slots else None
    source = source_slots[0] if source_slots else None
    target_bucket = bucket(next(part for part in target.groups() if part)) if target else followup_bucket
    period = date_range_for(message, today)
    if isinstance(period, str):
        return period
    start, end = period
    amounts = MONEY.findall(message)
    if len(amounts) > 1 or (not amounts and re.search(r"₹|\brs\b|\binr\b", message)):
        return "Please give one expense amount."
    if not amounts:
        amounts = re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d{1,2})?(?![\w.])", DATE.sub(" ", message))
    if len(amounts) > 1 or any(len(value) > 16 for value in amounts):
        return "Please give one valid expense amount."
    amount = Decimal(amounts[0].replace(",", "")) if amounts else None
    details = message[starter.end():] if starter else message
    # Strip only recognized clues, so unsupported dates or extra words cannot silently broaden a match.
    for pattern in (DATE, MONEY, BARE_MONEY, RECENT):
        details = pattern.sub(" ", details)
    if amount is not None:
        details = re.sub(r"(?<![\w.])\d[\d,]*(?:\.\d{1,2})?(?![\w.])", " ", details)
    if target:
        offset = max(0, starter.end() - target.start()) if starter else 0
        details = details.replace(target[0][offset:], " ", 1)
    if source:
        details = details.replace(source[0], " ")
    details = re.sub(r"\b(?:yesterday|today|kal|aaj|last week|this week|last month|this month)\b", " ", details)
    details = re.sub(r"\b(?:my|the|a|it|this|that|isko|ka|ki|ko|please|payments?|transactions?|expenses?|category|bucket|on|between|from|to|and|for|badalo|badal|daalo|daal|karo|kar|do|one|back|as|me|mein|se|of|make|mark)\b", " ", details)
    merchant = " ".join(keywords(details))
    category_name = merchant if merchant in CATEGORIES else (
        fuzzy_choice(merchant, CATEGORIES) if re.search(r"\bcategory\b", message) else None
    )
    category = CATEGORIES.get(category_name)
    if category:
        merchant = ""
    recent = bool(RECENT.search(message))
    if re.search(r"\d[/.-]\d|\b(?:tomorrow|ago|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", details):
        return "Please give an exact date, such as 2026-12-07."
    if not target_bucket:
        return "Which bucket should I move the expense to: Needs, Wants, or Savings?"
    if not (merchant or amount is not None or start or recent or category or allow_reference):
        return "Which expense should I move? Give its merchant, amount, or date."
    return EditQuery(target_bucket, merchant, amount, start, end, recent,
                     bucket(source[1] or source[2]) if source else None, category)


def merchant_label(row: Transaction) -> str:
    if row.source_type == "web":
        return search_text(row.note or "", row.source_type, row.bucket, row.category).merchant or ""
    return merchant_identity(captured_payee(row)) or ""


def matching_expenses(db: Session, owner_id: int, query: EditQuery, category: str | None = None):
    """Debits outside investment holdings; exact normalized merchant and exact paise."""
    stmt = select(Transaction).where(
        Transaction.user_id == owner_id, Transaction.txn_type == "debit", Transaction.is_investment.is_(False),
        Transaction.kind == "expense", Transaction.bucket != "Transfer",
    )
    if query.start:
        stmt = stmt.where(Transaction.txn_date.between(query.start.isoformat(), query.end.isoformat()))
    if query.source:
        stmt = stmt.where(Transaction.bucket == query.source)
    if category:
        stmt = stmt.where(Transaction.category == category)
    if query.amount is not None:
        amount = float(query.amount)
        stmt = stmt.where(Transaction.amount.between(amount - 0.0049, amount + 0.0049))
    rows = db.scalars(stmt.order_by(Transaction.txn_date.desc(), Transaction.timestamp_ms.desc().nulls_last(), Transaction.id.desc()))
    if not query.merchant:
        yield from rows
        return
    who = merchant_identity(query.merchant) or query.merchant
    labelled = [(row, merchant_label(row)) for row in rows]
    names = [(row, merchant_identity(label) or label) for row, label in labelled if label]
    selected = fuzzy_choice(who, (name for _, name in names), threshold=0.87)
    if selected:
        yield from (row for row, name in names if name == selected)


def search_my_transactions(db: Session, owner_id: int, query: EditQuery) -> list[Transaction]:
    matches = []
    for row in matching_expenses(db, owner_id, query, query.category):
        if query.recent and matches and row.txn_date != matches[0].txn_date:
            break
        matches.append(row)
        if len(matches) == 5:
            break
    return matches
