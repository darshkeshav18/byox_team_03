"""Authenticated CSV bank statement preview and explicit versioned verification routes.

Reuses Workstream B's pure CSV parser (`parse_statement_csv`), reference extractor,
and one-to-one matcher (`match_statement_to_ledger`) under Vercel serverless byte
and row bounds (1 MB UTF-8 CSV / 2,000 rows max).
"""

from __future__ import annotations

import logging
import secrets
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from backend.database import get_db
from backend.models import Transaction, User
from backend.routers.user_data import LEDGER_REFRESH, serialize_transaction
from backend.schemas import ExpenseSchema, LedgerRowRef
from backend.security import ApiError, get_current_user
from backend.services.categorizer import confident_category
from backend.services.merchant_memory import remembered_category
from backend.services.statements import (
    LedgerEntry,
    extract_reference,
    match_statement_to_ledger,
    to_paise,
)
from backend.services.statements.parser import parse_statement_csv

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/statements", tags=["statements"])

MAX_STATEMENT_BYTES = 1_048_576  # 1 MB CSV cap (well inside Vercel 4.5 MB payload limit)
MAX_STATEMENT_ROWS = 2_000


class StatementPreviewRequest(BaseModel):
    filename: str = Field(default="statement.csv", max_length=160)
    csvText: str = Field(min_length=1)


class PreviewStatementRowSchema(BaseModel):
    rowId: str
    date: str
    amount: float
    direction: Literal["debit", "credit"]
    description: str
    reference: str | None = None


class PreviewLedgerRowSchema(BaseModel):
    ledgerId: str
    rowVersion: int
    date: str
    amount: float
    direction: Literal["debit", "credit"]
    note: str
    bucket: str
    category: str
    reference: str | None = None


class StatementMatchItemSchema(BaseModel):
    statementRow: PreviewStatementRowSchema
    ledgerEntry: PreviewLedgerRowSchema
    matchedBy: str
    differences: list[str]
    dateGapDays: int


class StatementAmbiguousGroupSchema(BaseModel):
    statementRows: list[PreviewStatementRowSchema]
    ledgerEntries: list[PreviewLedgerRowSchema]


class StatementRowErrorSchema(BaseModel):
    lineNumber: int
    message: str


class StatementPreviewResponse(BaseModel):
    filename: str
    sizeLimitBytes: int = MAX_STATEMENT_BYTES
    rowCount: int
    skippedLinesCount: int
    parseErrors: list[StatementRowErrorSchema]
    matched: list[StatementMatchItemSchema]
    different: list[StatementMatchItemSchema]
    ambiguous: list[StatementAmbiguousGroupSchema]
    statementOnly: list[PreviewStatementRowSchema]
    ledgerOnly: list[PreviewLedgerRowSchema]


class StatementCorrectionItem(LedgerRowRef):
    amount: float | None = Field(default=None, gt=0)
    date: str | None = Field(default=None, min_length=10, max_length=10)


class StatementAdditionItem(BaseModel):
    rowId: str = Field(min_length=1, max_length=32)
    createKey: str = Field(min_length=1, max_length=64)
    amount: float = Field(gt=0)
    date: str = Field(min_length=10, max_length=10)
    direction: Literal["debit", "credit"]
    description: str = Field(default="", max_length=255)


class StatementApplyRequest(BaseModel):
    verified: list[LedgerRowRef] = Field(default_factory=list)
    corrections: list[StatementCorrectionItem] = Field(default_factory=list)
    additions: list[StatementAdditionItem] = Field(default_factory=list)


class AppliedVerificationStatus(BaseModel):
    ledgerId: str
    rowVersion: int
    status: Literal["Verified", "Corrected"]


class StatementApplyResponse(BaseModel):
    success: bool = True
    verifiedCount: int
    correctedCount: int
    addedCount: int
    appliedStatuses: list[AppliedVerificationStatus]
    expenses: list[ExpenseSchema]


def _paise_to_rupees(paise: int) -> float:
    return round(paise / 100.0, 2)


def _to_preview_stmt(row) -> PreviewStatementRowSchema:
    return PreviewStatementRowSchema(
        rowId=row.row_id,
        date=row.date.isoformat(),
        amount=_paise_to_rupees(row.amount_paise),
        direction="credit" if row.direction == "credit" else "debit",
        description=row.description,
        reference=row.reference,
    )


def _to_preview_ledger(txn: Transaction, ref: str | None) -> PreviewLedgerRowSchema:
    return PreviewLedgerRowSchema(
        ledgerId=txn.ledger_id,
        rowVersion=txn.row_version,
        date=txn.txn_date,
        amount=float(txn.amount),
        direction="credit" if txn.txn_type == "credit" else "debit",
        note=txn.note,
        bucket=txn.bucket,
        category=txn.category,
        reference=ref,
    )


@router.post("/preview", response_model=StatementPreviewResponse)
def preview_statement_verification(
    payload: StatementPreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StatementPreviewResponse:
    """Parse a CSV bank statement and match against the user's ledger without modifying anything."""
    raw_bytes = payload.csvText.encode("utf-8")
    if len(raw_bytes) > MAX_STATEMENT_BYTES:
        raise ApiError(
            413,
            f"Statement CSV exceeds the {MAX_STATEMENT_BYTES // 1024} KB limit (1 MB) for serverless upload.",
        )

    parsed = parse_statement_csv(raw_bytes)
    if parsed.header_line is None and not parsed.rows:
        raise ApiError(
            400,
            "Could not detect a CSV header with Date, Description, and Amount/Debit/Credit columns.",
        )
    if len(parsed.rows) > MAX_STATEMENT_ROWS:
        raise ApiError(
            413,
            f"Statement has {len(parsed.rows)} rows; please upload at most {MAX_STATEMENT_ROWS} rows per file.",
        )

    if not parsed.rows:
        return StatementPreviewResponse(
            filename=payload.filename,
            rowCount=0,
            skippedLinesCount=len(parsed.skipped_lines),
            parseErrors=[StatementRowErrorSchema(lineNumber=e.line_number, message=e.message) for e in parsed.errors],
            matched=[],
            different=[],
            ambiguous=[],
            statementOnly=[],
            ledgerOnly=[],
        )

    stmt_rows = [r.to_statement_row() for r in parsed.rows]
    min_date = min(r.date for r in stmt_rows) - timedelta(days=35)
    max_date = max(r.date for r in stmt_rows) + timedelta(days=35)

    txns = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == current_user.id,
            Transaction.txn_date >= min_date.isoformat(),
            Transaction.txn_date <= max_date.isoformat(),
        )
        .order_by(Transaction.txn_date.asc(), Transaction.id.asc())
        .all()
    )

    txn_by_ledger_id: dict[str, Transaction] = {}
    ref_by_ledger_id: dict[str, str | None] = {}
    ledger_entries: list[LedgerEntry] = []
    for txn in txns:
        try:
            d = date.fromisoformat(str(txn.txn_date)[:10])
        except ValueError:
            continue
        ref = extract_reference(txn.raw_text) or extract_reference(txn.note)
        txn_by_ledger_id[txn.ledger_id] = txn
        ref_by_ledger_id[txn.ledger_id] = ref
        ledger_entries.append(
            LedgerEntry(
                id=txn.ledger_id,
                amount_paise=to_paise(txn.amount),
                direction="credit" if txn.txn_type == "credit" else "debit",
                date=d,
                reference=ref,
                description=txn.note or "",
            )
        )

    match_result = match_statement_to_ledger(stmt_rows, ledger_entries)

    def convert_match(m) -> StatementMatchItemSchema:
        txn = txn_by_ledger_id[m.ledger_entry.id]
        return StatementMatchItemSchema(
            statementRow=_to_preview_stmt(m.statement_row),
            ledgerEntry=_to_preview_ledger(txn, ref_by_ledger_id[txn.ledger_id]),
            matchedBy=m.matched_by,
            differences=list(m.differences),
            dateGapDays=m.date_gap_days,
        )

    return StatementPreviewResponse(
        filename=payload.filename,
        rowCount=len(stmt_rows),
        skippedLinesCount=len(parsed.skipped_lines),
        parseErrors=[StatementRowErrorSchema(lineNumber=e.line_number, message=e.message) for e in parsed.errors],
        matched=[convert_match(m) for m in match_result.matched],
        different=[convert_match(m) for m in match_result.different],
        ambiguous=[
            StatementAmbiguousGroupSchema(
                statementRows=[_to_preview_stmt(r) for r in grp.statement_rows],
                ledgerEntries=[
                    _to_preview_ledger(txn_by_ledger_id[e.id], ref_by_ledger_id[e.id])
                    for e in grp.ledger_entries
                ],
            )
            for grp in match_result.ambiguous
        ],
        statementOnly=[_to_preview_stmt(r) for r in match_result.statement_only],
        ledgerOnly=[_to_preview_ledger(txn_by_ledger_id[e.id], ref_by_ledger_id[e.id]) for e in match_result.ledger_only],
    )


def _categorize_statement_addition(db: Session, user_id: int, direction: str, description: str) -> tuple[str, str]:
    if direction == "credit":
        return "Savings", "Other Income"
    try:
        with db.begin_nested():
            remembered = remembered_category(db, user_id, description)
            if remembered is not None:
                return remembered
    except Exception as exc:  # noqa: BLE001
        logger.warning("Statement memory lookup failed (%s)", type(exc).__name__)
    try:
        suggestion = confident_category(description)
        if suggestion is not None:
            return suggestion.bucket, suggestion.category
    except Exception as exc:  # noqa: BLE001
        logger.warning("Statement rule categorization failed (%s)", type(exc).__name__)
    return "Uncategorized", "Uncategorized"


@router.post("/apply", response_model=StatementApplyResponse)
def apply_statement_verification(
    payload: StatementApplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StatementApplyResponse:
    """Apply user-approved statement verifications, corrections, and statement-only additions atomically."""
    if not payload.verified and not payload.corrections and not payload.additions:
        raise ApiError(400, "Select at least one matched, different, or statement-only row to apply.")

    requested_ids = {ref.ledgerId for ref in payload.verified} | {c.ledgerId for c in payload.corrections}
    existing_by_id: dict[str, Transaction] = {}
    if requested_ids:
        rows = (
            db.query(Transaction)
            .filter(Transaction.user_id == current_user.id, Transaction.ledger_id.in_(requested_ids))
            .all()
        )
        existing_by_id = {row.ledger_id: row for row in rows}

    statuses: list[AppliedVerificationStatus] = []
    verified_count = 0
    corrected_count = 0
    added_count = 0

    for ref in payload.verified:
        row = existing_by_id.get(ref.ledgerId)
        if row is None or row.row_version != ref.rowVersion:
            raise ApiError(409, LEDGER_REFRESH)
        statuses.append(
            AppliedVerificationStatus(ledgerId=row.ledger_id, rowVersion=row.row_version, status="Verified")
        )
        verified_count += 1

    corrected_rows: list[Transaction] = []
    for corr in payload.corrections:
        row = existing_by_id.get(corr.ledgerId)
        if row is None or row.row_version != corr.rowVersion:
            raise ApiError(409, LEDGER_REFRESH)
        if corr.date is not None:
            try:
                date.fromisoformat(corr.date)
            except ValueError:
                raise ApiError(400, f"Invalid correction date '{corr.date}'") from None
        if corr.amount is not None:
            row.amount = float(corr.amount)
        if corr.date is not None:
            row.txn_date = corr.date
        corrected_rows.append(row)
        corrected_count += 1

    added_rows: list[Transaction] = []
    for item in payload.additions:
        try:
            date.fromisoformat(item.date)
        except ValueError:
            raise ApiError(400, f"Invalid addition date '{item.date}'") from None

        existing_dup = (
            db.query(Transaction)
            .filter(Transaction.user_id == current_user.id, Transaction.create_key == item.createKey)
            .first()
        )
        if existing_dup is not None:
            statuses.append(
                AppliedVerificationStatus(
                    ledgerId=existing_dup.ledger_id,
                    rowVersion=existing_dup.row_version,
                    status="Verified",
                )
            )
            continue

        bucket, category = _categorize_statement_addition(db, current_user.id, item.direction, item.description)
        new_txn = Transaction(
            external_id=secrets.token_hex(4),
            create_key=item.createKey,
            user_id=current_user.id,
            amount=float(item.amount),
            txn_type=item.direction,
            bucket=bucket,
            category=category,
            txn_date=item.date,
            note=(item.description or "Statement import")[:255],
            source_type="statement",
        )
        db.add(new_txn)
        added_rows.append(new_txn)
        added_count += 1

    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise ApiError(409, LEDGER_REFRESH) from None

    for row in corrected_rows:
        db.refresh(row)
        statuses.append(
            AppliedVerificationStatus(ledgerId=row.ledger_id, rowVersion=row.row_version, status="Corrected")
        )
    for row in added_rows:
        db.refresh(row)
        statuses.append(
            AppliedVerificationStatus(ledgerId=row.ledger_id, rowVersion=row.row_version, status="Verified")
        )

    all_txns = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id)
        .order_by(Transaction.id.asc())
        .all()
    )
    return StatementApplyResponse(
        verifiedCount=verified_count,
        correctedCount=corrected_count,
        addedCount=added_count,
        appliedStatuses=statuses,
        expenses=[serialize_transaction(t) for t in all_txns],
    )
