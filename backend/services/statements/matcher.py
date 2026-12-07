"""Match bank statement rows to ledger entries, one-to-one.

Order of evidence:
1. Reference number. If a statement row and a ledger entry carry the same
   reference and direction, they are the same payment even when the amount or
   date disagree (the statement is then the correction).
2. Otherwise: same amount (compared in paise, i.e. whole numbers), same
   direction, dates no more than `date_window_days` apart. Closer dates win,
   then more similar text.

What counts as a correction: a different amount, or a date further apart than
`date_window_days` (only possible on a reference match; the user confirms it).
A date that is merely 1-2 days off with the same amount is a normal match:
banks often post a payment a day or two late. Both dates are kept, and the gap
is reported in `Match.date_gap_days`.

The matcher never guesses between look-alikes. If it cannot tell which ledger
entry belongs to a statement row, the whole group is returned as ambiguous.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher

from backend.services.categorizer.merchant import normalize_merchant
from backend.services.statements.reference import normalize_reference

DEFAULT_DATE_WINDOW_DAYS = 2
SIMILARITY_TIE_MARGIN = 0.1
MIN_REFERENCE_LENGTH_IN_TEXT = 8


def to_paise(amount: float | int | str | Decimal) -> int:
    """Convert a rupee amount to whole paise, so amounts can be compared exactly."""
    text = str(amount).replace(",", "").strip()
    return int((Decimal(text) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class LedgerEntry:
    """One transaction from the MoneyWise ledger, reduced to what matching needs."""

    id: str
    amount_paise: int
    direction: str  # "debit" | "credit"
    date: date
    reference: str | None = None
    description: str = ""


@dataclass(frozen=True)
class StatementRow:
    """One row parsed from a bank statement."""

    row_id: str
    amount_paise: int
    direction: str  # "debit" | "credit"
    date: date
    reference: str | None = None
    description: str = ""


@dataclass(frozen=True)
class Match:
    """A statement row paired with a ledger entry. `differences` lists what the statement corrects."""

    statement_row: StatementRow
    ledger_entry: LedgerEntry
    matched_by: str  # "reference" | "amount_date"
    differences: tuple[str, ...] = ()  # any of "amount", "date" (date only when beyond the window)
    date_gap_days: int = 0  # days between the two dates; both dates stay on the row and the entry


@dataclass(frozen=True)
class AmbiguousGroup:
    """Look-alike rows that cannot be paired with confidence; the user must decide."""

    statement_rows: tuple[StatementRow, ...]
    ledger_entries: tuple[LedgerEntry, ...]


@dataclass
class MatchResult:
    matched: list[Match] = field(default_factory=list)  # same amount, dates within the window
    different: list[Match] = field(default_factory=list)  # same payment, amount differs or date far off
    ambiguous: list[AmbiguousGroup] = field(default_factory=list)
    statement_only: list[StatementRow] = field(default_factory=list)
    ledger_only: list[LedgerEntry] = field(default_factory=list)


def _text_similarity(ledger_text: str, statement_text: str) -> float:
    """0..1 score: how much of the ledger's merchant text shows up in the statement description."""
    a, b = normalize_merchant(ledger_text), normalize_merchant(statement_text)
    if not a or not b:
        return 0.0
    words = [w for w in a.split() if len(w) >= 3]
    statement_words = set(b.split())
    overlap = sum(1 for w in words if w in statement_words) / len(words) if words else 0.0
    return max(overlap, SequenceMatcher(None, a, b).ratio())


def _same_reference(row: StatementRow, entry: LedgerEntry) -> bool:
    ledger_ref = normalize_reference(entry.reference)
    if not ledger_ref:
        return False
    if ledger_ref == normalize_reference(row.reference):
        return True
    # Statements often bury the reference inside the description ("UPI/4123.../SHOP").
    return (
        len(ledger_ref) >= MIN_REFERENCE_LENGTH_IN_TEXT
        and ledger_ref in normalize_reference(row.description)
    )


def _conflicting_references(row: StatementRow, entry: LedgerEntry) -> bool:
    row_ref, ledger_ref = normalize_reference(row.reference), normalize_reference(entry.reference)
    return bool(row_ref and ledger_ref and row_ref != ledger_ref)


def _date_gap(row: StatementRow, entry: LedgerEntry) -> int:
    return abs((row.date - entry.date).days)


def _make_match(row: StatementRow, entry: LedgerEntry, matched_by: str, date_window_days: int) -> Match:
    gap = _date_gap(row, entry)
    found = []
    if row.amount_paise != entry.amount_paise:
        found.append("amount")
    if gap > date_window_days:
        found.append("date")
    return Match(row, entry, matched_by, tuple(found), gap)


def _tied(score_a: tuple[int, float], score_b: tuple[int, float]) -> bool:
    """Two candidates are indistinguishable: same date gap and nearly the same text similarity."""
    return score_a[0] == score_b[0] and abs(score_a[1] - score_b[1]) < SIMILARITY_TIE_MARGIN


def match_statement_to_ledger(
    statement_rows: list[StatementRow],
    ledger_entries: list[LedgerEntry],
    date_window_days: int = DEFAULT_DATE_WINDOW_DAYS,
) -> MatchResult:
    """Pair statement rows with ledger entries. Each row and each entry is used at most once."""
    result = MatchResult()
    pairs: list[Match] = []
    free_rows = list(range(len(statement_rows)))
    free_entries = list(range(len(ledger_entries)))

    # Pass 1: reference numbers.
    for r in list(free_rows):
        row = statement_rows[r]
        for e in free_entries:
            entry = ledger_entries[e]
            if row.direction == entry.direction and _same_reference(row, entry):
                pairs.append(_make_match(row, entry, "reference", date_window_days))
                free_rows.remove(r)
                free_entries.remove(e)
                break

    # Pass 2: same amount and direction, dates close enough. score = (days apart, text similarity).
    scores: dict[tuple[int, int], tuple[int, float]] = {}
    candidates: dict[int, list[int]] = {}
    for r in free_rows:
        row = statement_rows[r]
        for e in free_entries:
            entry = ledger_entries[e]
            if row.amount_paise != entry.amount_paise or row.direction != entry.direction:
                continue
            gap = _date_gap(row, entry)
            if gap > date_window_days or _conflicting_references(row, entry):
                continue
            scores[(r, e)] = (gap, _text_similarity(entry.description, row.description))
            candidates.setdefault(r, []).append(e)

    def preference(r: int, e: int) -> tuple[int, float, int]:
        gap, similarity = scores[(r, e)]
        return (gap, -similarity, e)

    for r in candidates:
        candidates[r].sort(key=lambda e: preference(r, e))

    # Pair as many as possible (augmenting paths), each row trying its best candidate first.
    entry_to_row: dict[int, int] = {}

    def try_assign(r: int, visited: set[int]) -> bool:
        for e in candidates.get(r, []):
            if e in visited:
                continue
            visited.add(e)
            if e not in entry_to_row or try_assign(entry_to_row[e], visited):
                entry_to_row[e] = r
                return True
        return False

    for r in sorted(candidates, key=lambda r: preference(r, candidates[r][0])):
        try_assign(r, set())

    row_to_entry = {r: e for e, r in entry_to_row.items()}
    leftover_rows = [r for r in free_rows if r not in row_to_entry]
    leftover_entries = [e for e in free_entries if e not in entry_to_row]

    # A pair is only trusted if no unpaired look-alike could equally have taken its place.
    groups: list[tuple[set[int], set[int]]] = []
    for r, e in sorted(row_to_entry.items()):
        rival_entries = {x for x in leftover_entries if (r, x) in scores and _tied(scores[(r, x)], scores[(r, e)])}
        rival_rows = {x for x in leftover_rows if (x, e) in scores and _tied(scores[(x, e)], scores[(r, e)])}
        if not rival_entries and not rival_rows:
            pairs.append(_make_match(statement_rows[r], ledger_entries[e], "amount_date", date_window_days))
            continue
        rows, entries = {r} | rival_rows, {e} | rival_entries
        for group in [g for g in groups if g[0] & rows or g[1] & entries]:
            rows |= group[0]
            entries |= group[1]
            groups.remove(group)
        groups.append((rows, entries))

    grouped_rows = set().union(*(g[0] for g in groups)) if groups else set()
    grouped_entries = set().union(*(g[1] for g in groups)) if groups else set()

    for match in pairs:
        (result.different if match.differences else result.matched).append(match)
    for rows, entries in groups:
        result.ambiguous.append(
            AmbiguousGroup(
                tuple(statement_rows[r] for r in sorted(rows)),
                tuple(ledger_entries[e] for e in sorted(entries)),
            )
        )
    result.statement_only = [statement_rows[r] for r in leftover_rows if r not in grouped_rows]
    result.ledger_only = [ledger_entries[e] for e in leftover_entries if e not in grouped_entries]
    return result
