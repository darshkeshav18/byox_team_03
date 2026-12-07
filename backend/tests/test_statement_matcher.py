"""Workstream B tests: one-to-one statement-to-ledger matching (synthetic data only)."""

from datetime import date

from backend.services.statements import (
    LedgerEntry,
    StatementRow,
    match_statement_to_ledger,
    to_paise,
)


def row(row_id, rupees, day, description="", reference=None, direction="debit"):
    return StatementRow(row_id, to_paise(rupees), direction, date(2026, 12, day), reference, description)


def entry(entry_id, rupees, day, description="", reference=None, direction="debit"):
    return LedgerEntry(entry_id, to_paise(rupees), direction, date(2026, 12, day), reference, description)


def ids(matches):
    return sorted((m.statement_row.row_id, m.ledger_entry.id) for m in matches)


def test_to_paise_is_exact():
    assert to_paise(450) == 45000
    assert to_paise("1,850.00") == 185000
    assert to_paise(0.1 + 0.2) == 30
    assert to_paise(19.99) == 1999
    assert to_paise("12.345") == 1235


def test_exact_match_and_the_four_outcomes():
    result = match_statement_to_ledger(
        [row("s1", 450, 3, "UPI/DEMO CAFE"), row("s2", 1200, 5, "DEMO MART"), row("s3", 75, 9, "ATM FEE")],
        [entry("l1", 450, 3, "Demo Cafe"), entry("l2", 1200, 4, "Demo Mart"), entry("l3", 999, 20, "Cash to friend")],
    )
    # s2 / l2 are one day apart: still a normal match (Verified), with both dates kept.
    assert ids(result.matched) == [("s1", "l1"), ("s2", "l2")]
    assert result.different == []
    late = next(m for m in result.matched if m.statement_row.row_id == "s2")
    assert late.matched_by == "amount_date" and late.differences == () and late.date_gap_days == 1
    assert (late.statement_row.date.day, late.ledger_entry.date.day) == (5, 4)
    assert next(m for m in result.matched if m.statement_row.row_id == "s1").date_gap_days == 0
    assert [r.row_id for r in result.statement_only] == ["s3"]
    assert [e.id for e in result.ledger_only] == ["l3"]
    assert result.ambiguous == []


def test_date_window_and_direction_are_respected():
    result = match_statement_to_ledger(
        [row("s1", 500, 10), row("s2", 300, 10, direction="credit")],
        [entry("l1", 500, 13), entry("l2", 300, 10, direction="debit")],
    )
    assert result.matched == [] and result.different == []
    assert len(result.statement_only) == 2 and len(result.ledger_only) == 2

    wider = match_statement_to_ledger([row("s1", 500, 10)], [entry("l1", 500, 13)], date_window_days=3)
    assert ids(wider.matched) == [("s1", "l1")]
    assert wider.matched[0].date_gap_days == 3

    two_days = match_statement_to_ledger([row("s1", 500, 10)], [entry("l1", 500, 12)])
    assert ids(two_days.matched) == [("s1", "l1")] and two_days.different == []


def test_reference_match_wins_and_reports_amount_and_date_corrections():
    result = match_statement_to_ledger(
        [row("s1", 451.50, 8, "UPI/412345678901/DEMO CAFE")],
        [entry("l1", 450, 2, "Demo Cafe", reference="0412345678901"), entry("l2", 451.50, 8, "Demo Cafe")],
    )
    assert ids(result.different) == [("s1", "l1")]
    assert result.different[0].matched_by == "reference"
    assert result.different[0].differences == ("amount", "date")
    assert result.different[0].date_gap_days == 6
    assert [e.id for e in result.ledger_only] == ["l2"]


def test_reference_match_only_counts_amount_or_far_off_dates_as_corrections():
    same_amount_next_day = match_statement_to_ledger(
        [row("s1", 450, 3, reference="412345678901")], [entry("l1", 450, 2, reference="412345678901")]
    )
    assert ids(same_amount_next_day.matched) == [("s1", "l1")]
    assert same_amount_next_day.matched[0].matched_by == "reference"
    assert same_amount_next_day.matched[0].date_gap_days == 1

    amount_only = match_statement_to_ledger(
        [row("s1", 451, 3, reference="412345678901")], [entry("l1", 450, 2, reference="412345678901")]
    )
    assert amount_only.different[0].differences == ("amount",)

    date_far_off = match_statement_to_ledger(
        [row("s1", 450, 9, reference="412345678901")], [entry("l1", 450, 2, reference="412345678901")]
    )
    assert date_far_off.matched == []
    assert date_far_off.different[0].differences == ("date",)


def test_conflicting_references_never_match_on_amount():
    result = match_statement_to_ledger(
        [row("s1", 200, 6, reference="111111111111")],
        [entry("l1", 200, 6, reference="222222222222")],
    )
    assert result.matched == []
    assert [r.row_id for r in result.statement_only] == ["s1"]
    assert [e.id for e in result.ledger_only] == ["l1"]


def test_repeated_same_amount_payments_pair_one_to_one():
    result = match_statement_to_ledger(
        [row("s1", 50, 7, "DEMO TEA STALL"), row("s2", 50, 7, "DEMO TEA STALL")],
        [entry("l1", 50, 7, "Demo Tea Stall"), entry("l2", 50, 7, "Demo Tea Stall")],
    )
    assert len(result.matched) == 2
    assert {m.statement_row.row_id for m in result.matched} == {"s1", "s2"}
    assert {m.ledger_entry.id for m in result.matched} == {"l1", "l2"}
    assert result.ambiguous == [] and result.statement_only == [] and result.ledger_only == []


def test_more_lookalikes_in_ledger_than_statement_is_ambiguous_not_guessed():
    result = match_statement_to_ledger(
        [row("s1", 50, 7, "DEMO TEA STALL")],
        [entry("l1", 50, 7, "Demo Tea Stall"), entry("l2", 50, 7, "Demo Tea Stall"), entry("l3", 80, 7, "Other")],
    )
    assert result.matched == [] and result.different == []
    assert len(result.ambiguous) == 1
    assert [r.row_id for r in result.ambiguous[0].statement_rows] == ["s1"]
    assert [e.id for e in result.ambiguous[0].ledger_entries] == ["l1", "l2"]
    assert result.statement_only == []
    assert [e.id for e in result.ledger_only] == ["l3"]


def test_more_lookalikes_in_statement_than_ledger_is_ambiguous():
    result = match_statement_to_ledger(
        [row("s1", 50, 7, "DEMO TEA STALL"), row("s2", 50, 7, "DEMO TEA STALL")],
        [entry("l1", 50, 7, "Demo Tea Stall")],
    )
    assert result.matched == []
    assert [r.row_id for r in result.ambiguous[0].statement_rows] == ["s1", "s2"]
    assert [e.id for e in result.ambiguous[0].ledger_entries] == ["l1"]


def test_text_similarity_breaks_a_same_amount_same_day_tie():
    result = match_statement_to_ledger(
        [row("s1", 300, 12, "UPI/DEMO PHARMACY/Payment")],
        [entry("l1", 300, 12, "Demo Bakery"), entry("l2", 300, 12, "Demo Pharmacy")],
    )
    assert ids(result.matched) == [("s1", "l2")]
    assert [e.id for e in result.ledger_only] == ["l1"]
    assert result.ambiguous == []


def test_closer_date_wins_and_everyone_who_can_be_paired_is_paired():
    # s1 could take l1 (same day) or l2 (next day); s2 can only take l1. Both must end up paired.
    result = match_statement_to_ledger(
        [row("s1", 700, 15), row("s2", 700, 13)],
        [entry("l1", 700, 15), entry("l2", 700, 17)],
    )
    assert ids(result.matched + result.different) == [("s1", "l2"), ("s2", "l1")]
    assert result.statement_only == [] and result.ledger_only == []


def test_empty_inputs():
    assert match_statement_to_ledger([], []).matched == []
    only_ledger = match_statement_to_ledger([], [entry("l1", 10, 1)])
    assert [e.id for e in only_ledger.ledger_only] == ["l1"]
    only_statement = match_statement_to_ledger([row("s1", 10, 1)], [])
    assert [r.row_id for r in only_statement.statement_only] == ["s1"]
