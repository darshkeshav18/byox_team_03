"""Workstream B tests: reference-number extraction (synthetic texts only)."""

import pytest

from backend.services.statements import extract_reference, normalize_reference


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A/C XXXX1234 debited by 450.00 on 01Dec26 trf to Alex Store Refno 412345678901 If not u? call-1800111109", "412345678901"),
        ("Sent Rs.1,850.00 To Demo Cafe On 01-12-26. UPI Ref No 512345678902. Avl Bal Rs.32,036.50", "512345678902"),
        ("INR 300.00 debited towards Demo Mart; UPI Ref: 612345678903", "612345678903"),
        ("Rs:99.00 debited Fvg: Demo Shop RRN 712345678904 Avl Bal Rs:500.00", "712345678904"),
        ("Credited INR 5,000.00 by NEFT UTR HDFCN52026120112345", "HDFCN52026120112345"),
        ("Payment received. Txn ID: AB12CD345678", "AB12CD345678"),
        ("IMPS Ref no. 812345678905 credited Rs 10", "812345678905"),
        ("UPI/912345678906/DEMO CAFE/democafe@okbank/Payment", "912345678906"),
        ("UPI-DR-112345678907-DEMO STORE", "112345678907"),
        ("Reference number is\n  212345678908", "212345678908"),
    ],
)
def test_extract_reference_finds_labelled_numbers(text, expected):
    assert extract_reference(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        None,
        "A/C XXXX1234 debited by 450.00 on 01Dec26 trf to Alex Store If not u? call-1800111109",
        "SBI Transaction Alert Dear UPI user your refund of Rs 450.00 is processed",
        "Call 9876543210 for help. A/c 123456789012 debited Rs 20.00",
        "Ref no 12",
        "Transaction Alert: reference pending",
    ],
)
def test_extract_reference_ignores_unlabelled_numbers(text):
    assert extract_reference(text) is None


def test_normalize_reference():
    assert normalize_reference(" 0041-2345 6789/01 ") == "412345678901"
    assert normalize_reference("hdfcn520") == "HDFCN520"
    assert normalize_reference(None) == ""
