"""Authoritative bank SMS & notification parser ported from Kotlin BankParsers.kt."""

import re
from dataclasses import dataclass

AUTO_SKIP_PATTERNS: tuple[str, ...] = ("interest", "refund", "reversal", "cashback")

_NON_TXN_RE = re.compile(
    r"\b(?:otp|one[\s-]?time\s+password|verification\s+code|declined|failed|unsuccessful)\b",
    re.IGNORECASE,
)
_PROMO_RE = re.compile(
    r"\b(?:cashback\s+offer|promo\s*code|discount|flat\s+\d+%\s+off|get\s+\d+%\s+off|win\s+up\s+to|apply\s+now)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedTransaction:
    """Result of parsing a bank SMS or app notification."""

    amount: float
    type: str  # "debit" | "credit"
    reason: str | None
    available_balance: float | None
    bank: str
    auto_skip: bool = False


def _to_float(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        return float(raw.replace(",", "").strip())
    except ValueError:
        return None


def _is_non_transaction(text: str) -> bool:
    """Return True for OTPs, failed/declined alerts, and promotional messages."""
    return bool(_NON_TXN_RE.search(text) or _PROMO_RE.search(text))


def resolve_bank_label(source_type: str, sender_or_package: str) -> tuple[str, str] | None:
    """Resolve (pkg_hint, bank_label) from SMS sender or Android notification package."""
    low = sender_or_package.lower().strip()
    if source_type == "sms":
        if "canbnk" in low or "canara" in low:
            return "com.canara.app", "Canara"
        if "hdfcbk" in low or "hdfc" in low:
            return "com.hdfc.app", "HDFC"
        if "sbi" in low:
            return "com.sbi.app", "SBI"
        if "union" in low or "ubin" in low or "ubi" in low:
            return "com.unionbank.app", "Union Bank"
        return None

    # Notification package matching (exact parity with NotifListenerService.kt)
    if low == "com.sbi.sbifreedomplus" or "sbi" in low:
        return low, "SBI"
    if low == "com.snapwork.hdfc" or "hdfc" in low:
        return low, "HDFC"
    if low == "com.canarabank.mobility" or "canara" in low:
        return low, "Canara"
    if "unionbank" in low or "vyom" in low or "union" in low or "ubi" in low:
        return low, "Union Bank"
    if "super.payments" in low or "super.money" in low or "supermoney" in low:
        return low, "SuperMoney"
    return None


def _parse_canara(text: str, bank_label: str) -> ParsedTransaction | None:
    m_amt = re.search(r"INR\s?([0-9,]+(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
    amount = _to_float(m_amt.group(1)) if m_amt else None
    if amount is None:
        return None

    if re.search(r"\bDEBITED\b|\bDr\.?\b", text, re.IGNORECASE):
        txn_type = "debit"
    elif re.search(r"\bCREDITED\b|\bCr\.?\b", text, re.IGNORECASE):
        txn_type = "credit"
    else:
        return None

    m_reason = re.search(r"towards\s+([^.]+)", text, re.IGNORECASE) or re.search(
        r"\bto\s+([A-Za-z0-9 &._-]+?)\s*;", text, re.IGNORECASE
    )
    reason = m_reason.group(1).strip() if m_reason else None

    m_bal = re.search(
        r"(?:Total\s+)?Avail\.?bal\s+INR\s?([0-9,]+(?:\.[0-9]{1,2})?)", text, re.IGNORECASE
    ) or re.search(r"\bBal\s+INR\s?([0-9,]+(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
    avail_bal = _to_float(m_bal.group(1)) if m_bal else None

    return ParsedTransaction(amount=amount, type=txn_type, reason=reason, available_balance=avail_bal, bank=bank_label)


def _parse_hdfc(text: str, bank_label: str) -> ParsedTransaction | None:
    m_amt = re.search(r"(?:Rs\.?|INR|₹)\s?([0-9,]+(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
    amount = _to_float(m_amt.group(1)) if m_amt else None
    if amount is None:
        return None

    if re.search(r"\bSent\b|\bdebited\b|\bDR\b", text, re.IGNORECASE):
        txn_type = "debit"
    elif re.search(r"\bcredited\b|\bdeposited\b|\bCR\b", text, re.IGNORECASE):
        txn_type = "credit"
    else:
        return None

    m_reason = (
        re.search(r"\bTo\s+([A-Za-z0-9 .&_-]+?)\s+On\b", text, re.IGNORECASE)
        or re.search(r"\bat\s+([A-Za-z0-9 .&_-]+?)\s+on\b", text, re.IGNORECASE)
        or re.search(r"from\s+VPA\s+([A-Za-z0-9.@_-]+)", text, re.IGNORECASE)
    )
    reason = m_reason.group(1).strip() if m_reason else None

    m_bal = re.search(
        r"(?:Avl|Avail)\.?\s?[Bb]al\.?:?\s?(?:Rs\.?|INR|₹)?\s?([0-9,]+(?:\.[0-9]{1,2})?)",
        text,
    )
    avail_bal = _to_float(m_bal.group(1)) if m_bal else None

    return ParsedTransaction(amount=amount, type=txn_type, reason=reason, available_balance=avail_bal, bank=bank_label)


def _parse_sbi(text: str, bank_label: str) -> ParsedTransaction | None:
    if re.search(r"\bdebited\b", text, re.IGNORECASE):
        txn_type = "debit"
    elif re.search(r"\bcredited\b", text, re.IGNORECASE):
        txn_type = "credit"
    else:
        return None

    m_amt = re.search(
        r"(?:debited|credited)\s+by\s+(?:Rs\.?|INR|₹)?\s?([0-9,]+(?:\.[0-9]{1,2})?)",
        text,
        re.IGNORECASE,
    )
    amount = _to_float(m_amt.group(1)) if m_amt else None
    if amount is None:
        return None

    m_reason = re.search(r"trf to\s+([A-Za-z0-9 .&_-]+?)\s+If\b", text, re.IGNORECASE) or re.search(
        r"transfer from\s+([A-Za-z0-9 .&_-]+?)\s*-SBI", text, re.IGNORECASE
    )
    reason = m_reason.group(1).strip() if m_reason else None

    m_bal = re.search(
        r"(?:Avl|Avail)\.?\s?[Bb]al\.?:?\s?(?:Rs\.?|INR|₹)?\s?([0-9,]+(?:\.[0-9]{1,2})?)",
        text,
    )
    avail_bal = _to_float(m_bal.group(1)) if m_bal else None

    return ParsedTransaction(amount=amount, type=txn_type, reason=reason, available_balance=avail_bal, bank=bank_label)


def _parse_supermoney(text: str, bank_label: str) -> ParsedTransaction | None:
    m_amt = re.search(r"(?:₹|INR|Rs\.?)\s?([0-9,]+(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
    amount = _to_float(m_amt.group(1)) if m_amt else None
    if amount is None:
        return None

    if re.search(r"\b(received|credited|deposited)\b", text, re.IGNORECASE):
        txn_type = "credit"
    elif re.search(r"\b(sent|debited|paid)\b", text, re.IGNORECASE):
        txn_type = "debit"
    else:
        return None

    m_reason = re.search(
        r"(?:received from|sent to|paid to|to|from)\s+(.+?)(?:\s+(?:Deposited|on|at|from|to|in)\b|\.|\n|$)",
        text,
        re.IGNORECASE,
    )
    reason = m_reason.group(1).strip() if m_reason else "UPI Transfer"

    return ParsedTransaction(amount=amount, type=txn_type, reason=reason, available_balance=None, bank=bank_label)


def _parse_union_bank(text: str, bank_label: str) -> ParsedTransaction | None:
    m_amt = re.search(r"(?:Rs:?|INR|₹)\s?([0-9,]+(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
    amount = _to_float(m_amt.group(1)) if m_amt else None
    if amount is None:
        return None

    if re.search(r"\b(debited|debit|Dr\.?)\b", text, re.IGNORECASE):
        txn_type = "debit"
    elif re.search(r"\b(credited|credit|Cr\.?)\b", text, re.IGNORECASE):
        txn_type = "credit"
    else:
        return None

    m_reason = re.search(
        r"Fvg:\s*(.+?)(?:\s+(?:Avl|Avail|Bal|Available)\b|\.|\n|$)", text, re.IGNORECASE
    )
    reason = m_reason.group(1).strip() if m_reason else "Union Bank Transfer"

    m_bal = re.search(
        r"(?:Avl|Avail|Bal|Available)\s?Bal\s*(?:Rs:?|INR|₹)?\s?([0-9,]+(?:\.[0-9]{1,2})?)",
        text,
        re.IGNORECASE,
    )
    avail_bal = _to_float(m_bal.group(1)) if m_bal else None

    return ParsedTransaction(amount=amount, type=txn_type, reason=reason, available_balance=avail_bal, bank=bank_label)


def parse_transaction_message(pkg_or_sender: str, bank_label: str, text: str) -> ParsedTransaction | None:
    """Parse a bank SMS or notification into a structured ParsedTransaction, or None if invalid/ignored."""
    clean_text = re.sub(r"\s+", " ", text or "").strip()
    if not clean_text or _is_non_transaction(clean_text):
        return None

    pkg_low = pkg_or_sender.lower()
    parsed: ParsedTransaction | None = None

    if "sbi" in pkg_low:
        parsed = _parse_sbi(clean_text, bank_label)
    elif "hdfc" in pkg_low:
        parsed = _parse_hdfc(clean_text, bank_label)
    elif "canara" in pkg_low:
        parsed = _parse_canara(clean_text, bank_label)
    elif "union" in pkg_low or "ubi" in pkg_low or "vyom" in pkg_low:
        parsed = _parse_union_bank(clean_text, bank_label)
    elif "super.payments" in pkg_low or "super.money" in pkg_low or "supermoney" in pkg_low:
        parsed = _parse_supermoney(clean_text, bank_label)

    if parsed is None:
        return None

    reason_low = (parsed.reason or "").lower()
    text_low = clean_text.lower()
    is_auto_skip = any(pat in reason_low or pat in text_low for pat in AUTO_SKIP_PATTERNS)

    return ParsedTransaction(
        amount=parsed.amount,
        type=parsed.type,
        reason=parsed.reason,
        available_balance=parsed.available_balance,
        bank=parsed.bank,
        auto_skip=is_auto_skip,
    )


def quick_peek_extract(text: str) -> dict:
    """Reference mirror of QuickPeek.kt: checks skip rules and extracts (amount, direction)."""
    clean_text = re.sub(r"\s+", " ", text or "").strip()
    if not clean_text or _is_non_transaction(clean_text):
        return {"skip": True, "amount": None, "direction": None}

    lower = clean_text.lower()
    if any(pat in lower for pat in AUTO_SKIP_PATTERNS):
        return {"skip": True, "amount": None, "direction": None}

    # Direction extraction (debit vs credit)
    if re.search(r"\b(debited|debit|sent|paid|dr\.?)\b", clean_text, re.IGNORECASE):
        direction = "debit"
    elif re.search(r"\b(credited|credit|received|deposited|cr\.?)\b", clean_text, re.IGNORECASE):
        direction = "credit"
    else:
        return {"skip": True, "amount": None, "direction": None}

    # Amount extraction: prefer explicit debit/credit verb amount first, then currency prefix
    m_verb_amt = re.search(
        r"(?:debited|credited)\s+by\s+(?:Rs\.?|INR|₹)?\s?([0-9,]+(?:\.[0-9]{1,2})?)",
        clean_text,
        re.IGNORECASE,
    )
    # Strip trailing Available Balance segment before generic currency fallback so balance never wins over amount
    text_before_bal = re.split(r"\b(?:Total\s+)?(?:Avl|Avail|Available)\.?\s*Bal", clean_text, flags=re.IGNORECASE)[0]
    m_curr_amt = re.search(
        r"(?:Rs\.?:?|INR|₹)\s?([0-9,]+(?:\.[0-9]{1,2})?)",
        text_before_bal,
        re.IGNORECASE,
    )
    amount = _to_float(m_verb_amt.group(1) if m_verb_amt else (m_curr_amt.group(1) if m_curr_amt else None))
    if amount is None:
        return {"skip": True, "amount": None, "direction": None}

    # Credits auto-file silently without overlay
    if direction == "credit":
        return {"skip": True, "amount": amount, "direction": direction}

    return {"skip": False, "amount": amount, "direction": direction}
