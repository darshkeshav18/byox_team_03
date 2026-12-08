"""Remove sensitive details from bank SMS / notification text before it may leave the system.

Removed: reference numbers, balances, account and card numbers, phone numbers,
any other long number, and the customer's name in a "Dear <name>," greeting.
Kept: the payment amount and the merchant / payee text, which the categorizer needs.

Known limit: when the payee is a private person, their name is the "merchant
text" and is kept. That needs a decision in the privacy review.
"""

import re

from backend.services.statements.reference import LABELLED_REFERENCE_RE, UPI_PATH_REFERENCE_RE

_MONEY = r"(?:rs\.?:?|inr|₹)?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?"

_BALANCE_RE = re.compile(
    r"(\b(?:total\s+)?(?:(?:avl|avail|available)\.?\s*)?bal(?:ance)?\b\.?\s*(?:is|:|-)?)\s*" + _MONEY,
    re.IGNORECASE,
)
_ACCOUNT_RE = re.compile(
    r"\b(a/c|acct|acc|account|card)\b(?:\s*(?:no|number|ending(?:\s+(?:with|in))?))?\s*[.:]?\s*"
    r"(?=[x*\d]*\d)[x*\d]{3,}",
    re.IGNORECASE,
)
_GREETING_RE = re.compile(r"\bDear\s+(?!customer\b|user\b|sir\b|madam\b)[A-Za-z][A-Za-z .]{1,40}?(?=\s*[,:])", re.IGNORECASE)
_MOBILE_RE = re.compile(r"(?<![\d.,])(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_TOLL_FREE_RE = re.compile(r"(?<!\d)1800[\s-]?\d{3}[\s-]?\d{3,4}(?!\d)")
_LONG_NUMBER_RE = re.compile(r"(?<![\d.,])\d{9,}(?![\d.,]*\d)")


def _replace_group(pattern: re.Pattern[str], text: str, placeholder: str) -> str:
    """Replace only the captured reference inside each match, keeping its label."""
    return pattern.sub(lambda m: m.group(0).replace(m.group(1), placeholder), text)


def redact_capture_text(text: str | None) -> str:
    """Return the text with sensitive details replaced by placeholders such as [REF] and [BALANCE]."""
    if not text:
        return ""
    redacted = re.sub(r"\s+", " ", text).strip()
    redacted = _replace_group(LABELLED_REFERENCE_RE, redacted, "[REF]")
    redacted = _replace_group(UPI_PATH_REFERENCE_RE, redacted, "[REF]")
    redacted = _BALANCE_RE.sub(lambda m: f"{m.group(1).rstrip()} [BALANCE]", redacted)
    redacted = _ACCOUNT_RE.sub(lambda m: f"{m.group(1)} [ACCOUNT]", redacted)
    redacted = _GREETING_RE.sub("Dear Customer", redacted)
    redacted = _TOLL_FREE_RE.sub("[PHONE]", redacted)
    redacted = _MOBILE_RE.sub("[PHONE]", redacted)
    redacted = _LONG_NUMBER_RE.sub("[NUMBER]", redacted)
    return redacted
