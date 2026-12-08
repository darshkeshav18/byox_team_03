"""A stable merchant identity for remembering the user's own category choices."""

import re
import unicodedata

from backend.services.categorizer.merchant import normalize_merchant
from backend.services.categorizer.rules import GENERIC_CONFIDENCE, RULES

MAX_IDENTITY_LENGTH = 128
MIN_IDENTITY_LENGTH = 3

# Banks often put a reference number after the payee ("trf to NAME Refno 123456789012").
# It is different on every payment, so it must not be part of who the merchant is.
_REFERENCE_TAIL_RE = re.compile(
    r"\b(?:ref(?:erence)?\s*\.?\s*(?:no|number|num|id)?|utr|rrn|txn\s*(?:id|no)?)\s*[.:#-]?\s*\d{4,}.*$",
    re.IGNORECASE,
)
# A long run of digits on its own is a reference, phone or account number, never part of a name.
_LONG_NUMBER_LENGTH = 6

# Words that describe a kind of place or payment, not one particular merchant.
# A name made only of these ("Mart", "Medical Store") is never remembered,
# because it would also match unrelated shops.
_GENERIC_WORDS = frozenset(
    {
        "mart", "store", "stores", "shop", "shops", "supermarket", "market", "kirana", "general", "traders",
        "trading", "enterprise", "enterprises", "agency", "agencies", "services", "service", "cafe", "restaurant",
        "hotel", "bakery", "canteen", "mess", "medical", "medicals", "pharmacy", "hospital", "clinic", "fuel",
        "petrol", "pump", "station", "online", "order", "payment", "payments", "pay", "paid", "upi", "transfer",
        "txn", "transaction", "bank", "merchant", "india", "the", "and", "of", "to", "sri", "shri", "new",
    }
    | {word for keyword, _, _, confidence in RULES if confidence == GENERIC_CONFIDENCE for word in keyword.split()}
)


def merchant_identity(merchant_text: str | None) -> str | None:
    """Return the key under which this merchant is remembered, or None when it cannot be identified.

    The key is the cleaned-up name: lowercase, accents removed, punctuation and
    company words dropped ("Campus Café Pvt. Ltd." -> "campus cafe"), and any
    reference number removed ("Campus Cafe Refno 123456789012" -> "campus cafe").
    Two payments are the same merchant only when their keys are exactly equal.
    """
    if not merchant_text:
        return None
    folded = "".join(
        char for char in unicodedata.normalize("NFKD", merchant_text) if not unicodedata.combining(char)
    )
    without_reference = _REFERENCE_TAIL_RE.sub("", folded)
    key = " ".join(
        word
        for word in normalize_merchant(without_reference).split()
        if not (word.isdigit() and len(word) >= _LONG_NUMBER_LENGTH)
    )
    if len(key) < MIN_IDENTITY_LENGTH or len(key) > MAX_IDENTITY_LENGTH:
        return None
    words = key.split()
    if all(word.isdigit() for word in words):
        return None  # a bare phone or account number is not a merchant name
    if all(word in _GENERIC_WORDS or word.isdigit() for word in words):
        return None
    return key
