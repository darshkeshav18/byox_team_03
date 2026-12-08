"""Rule-based categorization for well-known merchants (funnel step 1, no AI).

A rule is a keyword (one or more words) mapped to a bucket and category from
CATEGORIES_MAPPING. A keyword matches only on whole words, so "ola" does not
match "cola". When several keywords match, the longest one wins, so
"swiggy instamart" (Groceries) beats "swiggy" (Food Delivery).

Banks often send names run together ("BLINKITCOMMERCE"). For brand keywords of
at least 5 letters, a name that starts with the keyword also matches, at a
lower confidence. Generic words such as "hospital" never match this way, so
"hospitality" is not treated as Medical.
"""

from dataclasses import dataclass

from backend.services.categorizer.merchant import normalize_merchant
from backend.services.constants import CATEGORIES_MAPPING

BRAND_CONFIDENCE = 0.9
GENERIC_CONFIDENCE = 0.6
RUN_TOGETHER_CONFIDENCE = 0.75
MIN_RUN_TOGETHER_KEYWORD_LENGTH = 5


@dataclass(frozen=True)
class Suggestion:
    """A predicted bucket and category for one transaction."""

    bucket: str
    category: str
    confidence: float
    reason: str
    source: str = "rule"


# (bucket, category, confidence) -> keywords. Keywords must already be in normalize_merchant() form.
_RULE_GROUPS: list[tuple[str, str, float, tuple[str, ...]]] = [
    ("Wants", "Food Delivery", BRAND_CONFIDENCE, ("swiggy", "zomato", "eatsure", "box8")),
    (
        "Wants",
        "Dining Out",
        BRAND_CONFIDENCE,
        ("dominos", "mcdonalds", "kfc", "starbucks", "pizza hut", "burger king", "cafe coffee day", "barbeque nation"),
    ),
    (
        "Needs",
        "Groceries",
        BRAND_CONFIDENCE,
        (
            "bigbasket",
            "blinkit",
            "zepto",
            "swiggy instamart",
            "instamart",
            "dmart",
            "jiomart",
            "reliance fresh",
            "natures basket",
            "licious",
            "country delight",
        ),
    ),
    (
        "Wants",
        "OTT Subscriptions",
        BRAND_CONFIDENCE,
        (
            "netflix",
            "hotstar",
            "jiohotstar",
            "spotify",
            "prime video",
            "amazon prime",
            "zee5",
            "sonyliv",
            "youtube premium",
            "jiocinema",
            "apple music",
        ),
    ),
    (
        "Wants",
        "Shopping",
        BRAND_CONFIDENCE,
        ("amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "tata cliq", "decathlon", "croma", "ikea", "lenskart"),
    ),
    ("Wants", "Entertainment", BRAND_CONFIDENCE, ("bookmyshow", "pvr", "inox", "pvr inox")),
    (
        "Needs",
        "Transport",
        BRAND_CONFIDENCE,
        (
            "uber",
            "uberindia",
            "ola",
            "olacabs",
            "rapido",
            "namma yatri",
            "irctc",
            "redbus",
            "bmrcl",
            "namma metro",
            "bmtc",
            "fastag",
            "indian oil",
            "hpcl",
            "bharat petroleum",
        ),
    ),
    (
        "Needs",
        "Utilities",
        BRAND_CONFIDENCE,
        ("bescom", "bwssb", "airtel", "jio", "bsnl", "act fibernet", "tata power", "tata play", "indane", "bharat gas"),
    ),
    ("Needs", "Utilities", GENERIC_CONFIDENCE, ("electricity", "broadband")),
    (
        "Needs",
        "Medical",
        BRAND_CONFIDENCE,
        ("apollo pharmacy", "apollo hospitals", "apollo 247", "pharmeasy", "1mg", "tata 1mg", "netmeds", "medplus", "practo"),
    ),
    ("Needs", "Medical", GENERIC_CONFIDENCE, ("pharmacy", "hospital", "clinic", "diagnostics", "medicals")),
    ("Needs", "Rent", BRAND_CONFIDENCE, ("nobroker",)),
    ("Needs", "Rent", GENERIC_CONFIDENCE, ("rent",)),
    ("Needs", "EMI", BRAND_CONFIDENCE, ("bajaj finance", "bajaj finserv")),
    ("Needs", "EMI", GENERIC_CONFIDENCE, ("emi", "loan")),
    ("Savings", "Stocks", BRAND_CONFIDENCE, ("zerodha", "upstox", "angel one")),
    ("Savings", "Mutual Funds", BRAND_CONFIDENCE, ("kuvera", "mutual fund")),
    ("Savings", "Mutual Funds", GENERIC_CONFIDENCE, ("groww",)),
    ("Savings", "PPF", GENERIC_CONFIDENCE, ("ppf",)),
]

# Flattened as (keyword, bucket, category, confidence), longest keyword first so the most specific rule wins.
RULES: list[tuple[str, str, str, float]] = sorted(
    (
        (keyword, bucket, category, confidence)
        for bucket, category, confidence, keywords in _RULE_GROUPS
        for keyword in keywords
    ),
    key=lambda rule: (-len(rule[0]), rule[0]),
)


def _match_kind(keyword: str, merchant_key: str, is_brand: bool) -> str | None:
    """Return "word" for a whole-word match, "run_together" for a name starting with the keyword, else None."""
    compact_keyword = keyword.replace(" ", "")
    compact_merchant = merchant_key.replace(" ", "")
    # Whole words, or the same text once spaces are ignored ("big basket" == "bigbasket").
    if f" {keyword} " in f" {merchant_key} " or compact_keyword == compact_merchant:
        return "word"
    if not is_brand or len(compact_keyword) < MIN_RUN_TOGETHER_KEYWORD_LENGTH:
        return None
    if compact_merchant.startswith(compact_keyword):
        return "run_together"
    if any(word.startswith(compact_keyword) for word in merchant_key.split()):
        return "run_together"
    return None


def categorize_by_rules(
    merchant_text: str | None,
    txn_type: str = "debit",
    user_bucket: str | None = None,
) -> Suggestion | None:
    """Suggest a bucket and category for a debit from its merchant text, or None when no rule applies.

    If the user already chose a bucket (Needs / Wants / Savings), it is never overridden:
    a rule pointing at a different bucket gives no suggestion.
    """
    if txn_type != "debit":
        return None

    merchant_key = normalize_merchant(merchant_text)
    if not merchant_key:
        return None

    for keyword, bucket, category, confidence in RULES:
        kind = _match_kind(keyword, merchant_key, is_brand=confidence >= BRAND_CONFIDENCE)
        if kind is None:
            continue
        if user_bucket in CATEGORIES_MAPPING and user_bucket != bucket:
            return None
        if kind == "run_together":
            return Suggestion(
                bucket=bucket,
                category=category,
                confidence=RUN_TOGETHER_CONFIDENCE,
                reason=f"Name starts with known merchant: {keyword}",
            )
        return Suggestion(
            bucket=bucket,
            category=category,
            confidence=confidence,
            reason=f"Known merchant: {keyword}",
        )
    return None
