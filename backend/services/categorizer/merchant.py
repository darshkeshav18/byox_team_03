"""Clean up the payee text that bank messages give us into a comparable merchant key."""

import re

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_merchant(text: str | None) -> str:
    """Return a lowercase, space-separated merchant key, or "" when there is nothing usable.

    Examples: "SWIGGY*Order" -> "swiggy order", "zomato.payu@hdfcbank" -> "zomato payu".
    For a UPI ID (name@bank) only the part before the "@" is kept, because the part
    after it names the bank handle, not the merchant.
    """
    if not text:
        return ""
    lowered = text.strip().lower()
    if "@" in lowered and " " not in lowered:
        lowered = lowered.split("@", 1)[0]
    return _NON_ALNUM_RE.sub(" ", lowered).strip()
