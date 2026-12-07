"""Workstream B tests: redaction before any external AI call (synthetic texts only)."""

import json
import re
from pathlib import Path

import pytest

from backend.services.bank_parsers import parse_transaction_message, resolve_bank_label
from backend.services.categorizer import redact_capture_text

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "bank_parser_fixtures.json"
PARSER_CASES = [
    c
    for c in json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["cases"]
    if "parser" in c.get("suites", []) and c["parser"].get("matched")
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Dear Rahul Kumar, A/C XXXX1234 debited by 450.00 on 01Dec26 trf to Alex Store Refno 412345678901 If not u? call-1800111109",
            "Dear Customer, A/C [ACCOUNT] debited by 450.00 on 01Dec26 trf to Alex Store Refno [REF] If not u? call-[PHONE]",
        ),
        (
            "HDFC Bank: Sent Rs.1,850.00 To Demo Cafe On 01-12-26. UPI Ref No 512345678902. Avl Bal Rs.32,036.50",
            "HDFC Bank: Sent Rs.1,850.00 To Demo Cafe On 01-12-26. UPI Ref No [REF]. Avl Bal [BALANCE]",
        ),
        (
            "INR 300.00 debited from your account ending 9876 towards Demo Mart. Total Avail.bal INR 12,000.00",
            "INR 300.00 debited from your account [ACCOUNT] towards Demo Mart. Total Avail.bal [BALANCE]",
        ),
        (
            "Rs 99 paid to demo.shop@okbank via card no. XX4321. Queries: +91 98765 43210",
            "Rs 99 paid to demo.shop@okbank via card [ACCOUNT]. Queries: [PHONE]",
        ),
        (
            "UPI/912345678906/DEMO CAFE/9876543210@okbank/Payment 123456789012345",
            "UPI/[REF]/DEMO CAFE/[PHONE]@okbank/Payment [NUMBER]",
        ),
        ("Dear Customer, Rs 20.00 debited. Available Balance: Rs 5.50", "Dear Customer, Rs 20.00 debited. Available Balance: [BALANCE]"),
    ],
)
def test_redaction_examples(text, expected):
    assert redact_capture_text(text) == expected


def test_redaction_handles_empty_and_is_stable_when_repeated():
    assert redact_capture_text(None) == ""
    assert redact_capture_text("   ") == ""
    once = redact_capture_text("A/C XXXX1234 debited by 450.00 Refno 412345678901 Avl Bal Rs 9,999.00 call 1800111109")
    assert redact_capture_text(once) == once


@pytest.mark.parametrize("case", PARSER_CASES, ids=[c["id"] for c in PARSER_CASES])
def test_redaction_keeps_amount_and_merchant_for_every_parser_fixture(case):
    """After redaction the bank parser must still read the same amount, direction and merchant."""
    redacted = redact_capture_text(case["raw_text"])
    pkg_hint, bank_label = resolve_bank_label(case["source_type"], case["sender_or_package"])
    parsed = parse_transaction_message(pkg_hint, bank_label, redacted)

    assert parsed is not None
    assert parsed.amount == case["parser"]["amount"]
    assert parsed.type == case["parser"]["type"]
    assert parsed.reason == case["parser"]["reason"]
    assert parsed.available_balance is None
    assert not re.search(r"\d{9,}", redacted), "a long number survived redaction"
    assert not re.search(r"(?i)\b(?:a/c|acct|account)\s*[x*]*\d{3,}", redacted), "an account number survived redaction"
