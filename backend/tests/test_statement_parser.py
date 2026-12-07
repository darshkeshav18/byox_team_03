"""Workstream B tests: CSV statement parser (synthetic layouts only)."""

from datetime import date
from pathlib import Path

from backend.services.statements import LedgerEntry, match_statement_to_ledger, to_paise
from backend.services.statements.parser import parse_statement_csv

FIXTURES = Path(__file__).resolve().parents[2] / "shared" / "fixtures" / "statements"


def load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def summary(row):
    return (row.date, row.direction, row.amount_paise, row.balance_paise, row.reference)


def test_bank_a_separate_debit_credit_columns_and_slash_dates():
    parsed = parse_statement_csv(load("synthetic_bank_a.csv"))

    assert parsed.header_line == 6
    assert [summary(r) for r in parsed.rows] == [
        (date(2026, 12, 1), "debit", 45000, 4955000, "412345678901"),
        (date(2026, 12, 2), "debit", 5000, 4950000, "412345678902"),
        (date(2026, 12, 2), "debit", 5000, 4945000, "412345678903"),
        (date(2026, 12, 3), "credit", 2500000, 7445000, "DEMON52026120300001"),
        (date(2026, 12, 4), "debit", 200000, 7245000, None),
    ]
    assert parsed.rows[0].description == "UPI/412345678901/DEMO CAFE/democafe@okbank"
    assert parsed.rows[4].date == date(2026, 12, 4), "the transaction date is used, not the value date"


def test_bank_a_bad_rows_are_reported_and_junk_is_skipped():
    parsed = parse_statement_csv(load("synthetic_bank_a.csv"))

    errors = {e.line_number: e.message for e in parsed.errors}
    assert set(errors) == {13, 14, 15, 16}
    assert "not an amount" in errors[13]
    assert "not a date" in errors[14]
    assert "both the debit and the credit" in errors[15]
    assert "no amount" in errors[16]
    # Title lines, the blank line, opening / closing balance and the footer are skipped quietly.
    assert parsed.skipped_lines == [1, 2, 3, 4, 5, 7, 17, 18, 19]


def test_bank_b_single_amount_column_with_dr_cr_and_month_name_dates():
    parsed = parse_statement_csv(load("synthetic_bank_b.csv"))

    assert parsed.header_line == 3
    assert [summary(r) for r in parsed.rows] == [
        (date(2026, 12, 1), "debit", 45000, 955000, "0000512345678901"),
        (date(2026, 12, 2), "debit", 5000, 950000, "512345678902"),
        (date(2026, 12, 2), "debit", 5000, 945000, "512345678903"),
        (date(2026, 12, 3), "credit", 2500000, 3445000, None),
        (date(2026, 12, 5), "debit", 29900, 3415100, None),
    ]
    assert parsed.rows[0].description == "UPI-DEMO CAFE-democafe@okbank-Payment, thanks"
    assert [(e.line_number, e.message) for e in parsed.errors] == [(8, "'XX' is not Dr or Cr")]
    assert parsed.skipped_lines == [1, 2, 10, 11]


def test_other_layout_details():
    text = (
        "﻿Transaction Date;Particulars;Withdrawal Amt.;Deposit Amt.;Balance\n"
        "01.12.2026 14:05:11;DEMO SHOP;1 250,50;;\n"
    )
    # Semicolon-separated, time in the date cell, no reference column.
    parsed = parse_statement_csv(text.replace("1 250,50", "1250.50"))
    assert [summary(r) for r in parsed.rows] == [(date(2026, 12, 1), "debit", 125050, None, None)]

    signed = parse_statement_csv("Date,Details,Amount\n2026-12-01,DEMO SHOP,-99.00\n2026-12-02,DEMO REFUND,99.00\n03 Dec 2026,DEMO FEE,(10.00)\n")
    assert [(r.direction, r.amount_paise) for r in signed.rows] == [("debit", 9900), ("credit", 9900), ("debit", 1000)]

    suffix = parse_statement_csv("Date,Description,Amount\n01/12/26,DEMO SHOP,75.00 Dr\n02/12/26,DEMO PAYER,80.00 Cr\n")
    assert [(r.direction, r.amount_paise) for r in suffix.rows] == [("debit", 7500), ("credit", 8000)]


def test_no_header_or_empty_input_is_reported_not_raised():
    for content in ("", "just some text\nwith no table\n", b"\xff\xfe\x00junk"):
        parsed = parse_statement_csv(content)
        assert parsed.rows == []
        assert parsed.header_line is None
        assert [e.line_number for e in parsed.errors] == [0]


def test_parsed_rows_feed_the_matcher_including_repeated_same_amount_payments():
    parsed = parse_statement_csv(load("synthetic_bank_b.csv"))
    rows = [r.to_statement_row() for r in parsed.rows]
    ledger = [
        LedgerEntry("cafe", to_paise(450), "debit", date(2026, 12, 1), "512345678901", "Demo Cafe"),
        LedgerEntry("tea-1", to_paise(50), "debit", date(2026, 12, 2), None, "Demo Tea Stall"),
        LedgerEntry("tea-2", to_paise(50), "debit", date(2026, 12, 2), None, "Demo Tea Stall"),
        LedgerEntry("cash", to_paise(200), "debit", date(2026, 12, 6), None, "Cash to friend"),
    ]

    result = match_statement_to_ledger(rows, ledger)

    matched = {m.ledger_entry.id: m.statement_row.row_id for m in result.matched}
    assert matched["cafe"] == "line-4"
    assert {matched["tea-1"], matched["tea-2"]} == {"line-5", "line-6"}
    assert result.different == [] and result.ambiguous == []
    assert [r.row_id for r in result.statement_only] == ["line-7", "line-9"]
    assert [e.id for e in result.ledger_only] == ["cash"]
