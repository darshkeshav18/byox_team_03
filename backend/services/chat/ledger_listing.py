"""Build owner-filtered transaction lists locally, outside all model calls."""

import re
from dataclasses import replace
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from backend.services.chat.category_matching import DATE, EditQuery, date_range_for, matching_expenses, merchant_label
from backend.services.chat.chat_logic import date_range, rupees
from backend.services.chat.normalization import bucket, fuzzy_choice, normalize
from backend.services.constants import CATEGORIES_MAPPING

_CATEGORIES = {name.casefold(): name for names in CATEGORIES_MAPPING.values() for name in names}


def list_filters(message, today):
    question = normalize(message)
    period = date_range_for(question, today)
    if isinstance(period, str):
        return period
    start, end = period
    remainder = DATE.sub(" ", question)
    remainder = re.sub(r"\b(?:this|last) (?:week|month)\b|\b(?:today|yesterday|kal)\b", " ", remainder)
    remainder = re.sub(
        r"\b(?:show|list|display|pull|up|let|me|see|give|my|the|for|in|at|from|of|on|by|what|did|i|buy|were|"
        r"transactions?|ledger|spends|expenses|payments|purchases|debits|kharcha|kharche|dikhao|dikha|do|ka|ki|ke)\b",
        " ", remainder,
    )
    remainder = " ".join(re.findall(r"[\w]+", remainder))
    source = bucket(remainder)
    category = None if source else fuzzy_choice(remainder, _CATEGORIES)
    if remainder == "food":
        category = "food"
    return EditQuery("", "" if source or category else remainder, start=start or today.replace(day=1),
                     end=end or today, source=source), _CATEGORIES.get(category, category)


def list_transactions(db: Session, owner_id: int, message: str, today, *, limit: int = 10,
                      filters: tuple[EditQuery, str | None] | None = None) -> dict:
    recent = re.search(r"\blast\s+(\d{1,2})\s+(?:transactions|expenses|payments)\b", message)
    if recent:
        limit = max(1, min(10, int(recent[1])))
        message = message[:recent.start()] + message[recent.end():]
    if filters is None:
        filters = list_filters(message, today)
    if isinstance(filters, str):
        return {"reply": filters}
    query, category = filters
    if recent:
        query = replace(query, start=date.min, end=today)
    total = Decimal(0)
    count = 0
    items = []
    for row in matching_expenses(db, owner_id, query, None if category == "food" else category):
        if category == "food" and row.category not in {"Groceries", "Food Delivery", "Dining Out"}:
            continue
        count += 1
        total += Decimal(str(row.amount))
        if len(items) < limit:
            items.append({"merchant": merchant_label(row) or "Unknown merchant", "amount": row.amount,
                          "date": row.txn_date, "bucket": row.bucket})
    period = "all dates through today" if recent else date_range(query.start, query.end)
    return {
        "reply": f"Expense list for {period}. Total {rupees(total)}. Showing {len(items)} of {count}.",
        "transactions": items, "toolsUsed": ["transactions"], "editLocal": True,
    }
