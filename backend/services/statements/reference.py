"""Pull the UPI / bank reference number out of a bank SMS, notification or statement line."""

import re

MIN_REFERENCE_DIGITS = 6

# A label such as "UPI Ref No", "Refno", "RRN", "UTR" or "Txn ID", then the reference itself.
LABELLED_REFERENCE_RE = re.compile(
    r"\b(?:upi\s*ref(?:erence)?|ref(?:erence)?|rrn|utr|txn|transaction|imps|neft)"
    r"\s*(?:id|no|num|number)?\s*(?:is\b)?\s*[.:#-]*\s*"
    r"(?=[A-Z0-9]*\d)([A-Z0-9]{6,22})\b",
    re.IGNORECASE,
)

# Statement style: "UPI/412345678901/..." or "UPI-DR-412345678901".
UPI_PATH_REFERENCE_RE = re.compile(
    r"\bUPI\s*[/:-]\s*(?:(?:P2A|P2M|CR|DR)\s*[/:-]\s*)?(\d{9,16})\b",
    re.IGNORECASE,
)


def normalize_reference(reference: str | None) -> str:
    """Return a reference in comparable form: letters and digits only, upper case, no leading zeros."""
    if not reference:
        return ""
    return re.sub(r"[^A-Z0-9]", "", reference.upper()).lstrip("0")


def extract_reference(text: str | None) -> str | None:
    """Return the reference number found in the text, or None.

    Only labelled numbers are accepted. A bare long number is ignored because it
    could just as well be a phone number or an account number.
    """
    if not text:
        return None
    clean_text = re.sub(r"\s+", " ", text)
    for pattern in (LABELLED_REFERENCE_RE, UPI_PATH_REFERENCE_RE):
        for match in pattern.finditer(clean_text):
            candidate = match.group(1).upper()
            if sum(ch.isdigit() for ch in candidate) >= MIN_REFERENCE_DIGITS:
                return candidate
    return None
