"""Workstream B tests: rule-based categorizer (no AI, no database)."""

import json
from pathlib import Path

import pytest

from backend.services.categorizer import categorize_by_rules, normalize_merchant
from backend.services.categorizer.rules import RULES
from backend.services.constants import CATEGORIES_MAPPING

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "categorizer_fixtures.json"
CASES = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_shared_categorizer_fixtures(case):
    suggestion = categorize_by_rules(
        case["merchant_text"],
        txn_type=case.get("txn_type", "debit"),
        user_bucket=case.get("user_bucket"),
    )
    expected = case["expected"]
    if expected is None:
        assert suggestion is None
        return
    assert suggestion is not None
    assert (suggestion.bucket, suggestion.category) == (expected["bucket"], expected["category"])
    assert suggestion.source == "rule"
    assert 0 < suggestion.confidence <= 1
    if "confidence" in case:
        assert suggestion.confidence == case["confidence"]
    assert suggestion.reason


def test_every_rule_points_at_an_allowed_category_and_a_normalized_keyword():
    assert RULES
    for keyword, bucket, category, confidence in RULES:
        assert category in CATEGORIES_MAPPING[bucket], f"{keyword} -> {bucket}/{category} is not an allowed category"
        assert normalize_merchant(keyword) == keyword, f"keyword '{keyword}' is not in normalized form"
        assert 0 < confidence <= 1


def test_no_keyword_maps_to_two_different_categories():
    seen: dict[str, tuple[str, str]] = {}
    for keyword, bucket, category, _ in RULES:
        assert seen.setdefault(keyword, (bucket, category)) == (bucket, category)


def test_normalize_merchant():
    assert normalize_merchant("  SWIGGY*Order-123 ") == "swiggy order 123"
    assert normalize_merchant("zomato.payu@hdfcbank") == "zomato payu"
    assert normalize_merchant("Paid to shop@home today") == "paid to shop home today"
    assert normalize_merchant(None) == ""
    assert normalize_merchant("***") == ""
    assert normalize_merchant("Zepto Marketplace Pvt. Ltd.") == "zepto marketplace"
    assert normalize_merchant("www.bigbasket.com") == "bigbasket"
    assert normalize_merchant("Private Limited") == "private limited", "never clean a name down to nothing"
