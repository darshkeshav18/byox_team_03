"""Read a bank statement exported as CSV into clean rows.

Uses only Python's built-in csv module. The parser does not know any bank by
name: it finds the header row by its column names, so layouts with different
column names, date formats and amount styles all go through the same code.

A problem in one row never stops the parse. The row is reported in `errors`
and the remaining rows are still read.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import InvalidOperation

from backend.services.statements.matcher import StatementRow, to_paise
from backend.services.statements.reference import extract_reference

_DELIMITERS = (",", ";", "\t", "|")

# Column names after _normalize_header(), in order of preference.
_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("txn date", "transaction date", "tran date", "date", "posting date", "value date"),
    "description": (
        "description",
        "narration",
        "particulars",
        "transaction remarks",
        "remarks",
        "transaction details",
        "details",
    ),
    "debit": ("debit", "debit amount", "withdrawal", "withdrawals", "withdrawal amount", "dr", "dr amount"),
    "credit": ("credit", "credit amount", "deposit", "deposits", "deposit amount", "cr", "cr amount"),
    "amount": ("amount", "transaction amount", "txn amount"),
    "type": ("dr cr", "cr dr", "type", "txn type", "transaction type", "debit credit"),
    "balance": ("balance", "closing balance", "running balance", "available balance"),
    "reference": (
        "ref",
        "ref cheque",
        "chq ref",
        "chq ref number",
        "ref number",
        "reference",
        "reference number",
        "cheque",
        "cheque number",
        "utr",
        "transaction id",
        "txn id",
    ),
}

_DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%d-%b-%y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d %b %y",
    "%d/%b/%Y",
    "%Y-%m-%d",
)

_DEBIT_WORDS = {"dr", "d", "debit", "withdrawal"}
_CREDIT_WORDS = {"cr", "c", "credit", "deposit"}
_AMOUNT_SUFFIX_RE = re.compile(r"\s*\b(dr|cr)\.?$", re.IGNORECASE)
_CURRENCY_RE = re.compile(r"(?:rs\.?|inr|₹)", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedStatementRow:
    """One clean transaction row from a statement."""

    line_number: int
    date: date
    description: str
    direction: str  # "debit" | "credit"
    amount_paise: int
    balance_paise: int | None = None
    reference: str | None = None

    def to_statement_row(self) -> StatementRow:
        """Convert to the shape the matcher expects."""
        return StatementRow(
            row_id=f"line-{self.line_number}",
            amount_paise=self.amount_paise,
            direction=self.direction,
            date=self.date,
            reference=self.reference,
            description=self.description,
        )


@dataclass(frozen=True)
class RowError:
    """A row that looked like a transaction but could not be read."""

    line_number: int
    message: str


@dataclass
class ParsedStatement:
    rows: list[ParsedStatementRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    skipped_lines: list[int] = field(default_factory=list)  # titles, totals, footers, blank lines
    header_line: int | None = None


def _normalize_header(cell: str) -> str:
    """ "Ref No./Cheque No." -> "ref cheque", "Amount (INR)" -> "amount", "Withdrawal Amt." -> "withdrawal amount"."""
    words = re.sub(r"[^a-z0-9]+", " ", cell.lower()).split()
    replaced = ["amount" if w == "amt" else w for w in words]
    return " ".join(w for w in replaced if w not in {"inr", "rs", "no"})


def _find_columns(cells: list[str]) -> dict[str, int] | None:
    """Return {field: column index} if this row is the header row, else None."""
    names = [_normalize_header(c) for c in cells]
    columns: dict[str, int] = {}
    for field_name, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in names:
                columns[field_name] = names.index(alias)
                break
    has_amounts = "amount" in columns or ("debit" in columns and "credit" in columns)
    if "date" in columns and "description" in columns and has_amounts:
        return columns
    return None


def _parse_date(raw: str) -> date | None:
    text = raw.strip()
    if " " in text and ":" in text:  # drop a time such as "01/12/2026 14:05:11"
        text = text.split(" ", 1)[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _parse_money(raw: str) -> tuple[int | None, str | None]:
    """Return (paise, suffix) where suffix is "dr", "cr" or None. Paise is None for an empty cell.

    Raises ValueError when the cell has text that is not an amount.
    """
    text = _CURRENCY_RE.sub("", raw).strip()
    suffix = None
    suffix_match = _AMOUNT_SUFFIX_RE.search(text)
    if suffix_match:
        suffix = suffix_match.group(1).lower()
        text = text[: suffix_match.start()].strip()
    if text in {"", "-", "--"}:
        return None, suffix
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace(" ", "")
    try:
        paise = to_paise(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"'{raw.strip()}' is not an amount") from exc
    return (-paise if negative else paise), suffix


def _cell(cells: list[str], columns: dict[str, int], name: str) -> str:
    index = columns.get(name)
    if index is None or index >= len(cells):
        return ""
    return cells[index].strip()


def _amount_and_direction(cells: list[str], columns: dict[str, int]) -> tuple[int, str]:
    """Work out the amount in paise and whether it is a debit or a credit. Raises ValueError."""
    if "debit" in columns and "credit" in columns:
        debit, _ = _parse_money(_cell(cells, columns, "debit"))
        credit, _ = _parse_money(_cell(cells, columns, "credit"))
        debit, credit = abs(debit or 0), abs(credit or 0)
        if debit and credit:
            raise ValueError("both the debit and the credit column have an amount")
        if not debit and not credit:
            raise ValueError("no amount in the debit or credit column")
        return (debit, "debit") if debit else (credit, "credit")

    amount, suffix = _parse_money(_cell(cells, columns, "amount"))
    if not amount:
        raise ValueError("no amount")
    type_text = re.sub(r"[^a-z]", "", _cell(cells, columns, "type").lower())
    if type_text in _DEBIT_WORDS:
        direction = "debit"
    elif type_text in _CREDIT_WORDS:
        direction = "credit"
    elif type_text:
        raise ValueError(f"'{_cell(cells, columns, 'type')}' is not Dr or Cr")
    elif suffix:
        direction = "debit" if suffix == "dr" else "credit"
    else:
        direction = "debit" if amount < 0 else "credit"  # signed amounts: minus means money out
    return abs(amount), direction


def _reference(cells: list[str], columns: dict[str, int], description: str) -> str | None:
    raw = re.sub(r"[^A-Za-z0-9]", "", _cell(cells, columns, "reference")).upper()
    if len(raw) >= 6 and any(ch.isdigit() and ch != "0" for ch in raw):
        return raw
    return extract_reference(description)


def _decode(content: str | bytes) -> str:
    if isinstance(content, bytes):
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return content.decode("latin-1")
    return content.lstrip("﻿")


def _guess_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:40])
    return max(_DELIMITERS, key=sample.count)


def parse_statement_csv(content: str | bytes) -> ParsedStatement:
    """Parse CSV statement text (or bytes) into clean rows plus a list of rows that could not be read."""
    text = _decode(content)
    result = ParsedStatement()
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=_guess_delimiter(text))
    columns: dict[str, int] | None = None

    for cells in reader:
        line_number = reader.line_num
        if columns is None:
            columns = _find_columns(cells)
            if columns is None:
                result.skipped_lines.append(line_number)
            else:
                result.header_line = line_number
            continue

        date_text = _cell(cells, columns, "date")
        filled_cells = sum(1 for c in cells if c.strip())
        if filled_cells < 2 or not any(ch.isdigit() for ch in date_text):
            # Opening / closing balance lines, totals and blank lines carry no date;
            # footers such as "Page 1 of 1" fill a single cell.
            result.skipped_lines.append(line_number)
            continue

        txn_date = _parse_date(date_text)
        if txn_date is None:
            result.errors.append(RowError(line_number, f"'{date_text}' is not a date this parser understands"))
            continue

        try:
            amount_paise, direction = _amount_and_direction(cells, columns)
        except ValueError as exc:
            result.errors.append(RowError(line_number, str(exc)))
            continue

        description = re.sub(r"\s+", " ", _cell(cells, columns, "description")).strip()
        try:
            balance_paise, _ = _parse_money(_cell(cells, columns, "balance"))
        except ValueError:
            balance_paise = None

        result.rows.append(
            ParsedStatementRow(
                line_number=line_number,
                date=txn_date,
                description=description,
                direction=direction,
                amount_paise=amount_paise,
                balance_paise=balance_paise,
                reference=_reference(cells, columns, description),
            )
        )

    if columns is None:
        result.errors.append(
            RowError(0, "No header row found. Expected columns for date, description and amount (or debit and credit).")
        )
    return result
