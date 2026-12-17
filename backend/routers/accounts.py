"""Multi-account CRUD, duplicate merging, and balance/budget inclusion toggles (/api/accounts)."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Account, Transaction, User
from backend.schemas import (
    AccountCreateRequest,
    AccountMergeRequest,
    AccountSchema,
    AccountUpdateRequest,
)
from backend.security import ApiError, get_current_user
from backend.services.budget_503020 import signed_spend_effect

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def _now_as_of() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def serialize_account(
    acct: Account,
    txns: list[Transaction] | None = None,
    *,
    month_prefix: str | None = None,
) -> AccountSchema:
    """Serialize an Account ORM row with optional per-account txn count & monthly spend."""
    cur_month = month_prefix or datetime.now(timezone.utc).strftime("%Y-%m")
    rows = txns if txns is not None else []
    count = len(rows)
    acct_dict = {"includeInBudget": acct.include_in_budget}
    accts_map = {acct.external_id: acct_dict}
    spend = 0.0
    for t in rows:
        if not str(t.txn_date or "").startswith(cur_month):
            continue
        if t.kind == "transfer" or t.bucket == "Transfer":
            continue
        if t.txn_type == "credit" and t.kind != "expense":
            continue
        # Per-account spend reflects purchases minus refunds even when excluded from common budget
        amt = float(t.amount or 0)
        if t.txn_type == "credit" and t.kind == "expense":
            spend -= amt
        elif t.kind == "expense" and t.txn_type != "credit":
            spend += amt
    _ = accts_map

    return AccountSchema(
        id=acct.external_id,
        bank=acct.bank,
        accountType=acct.account_type,
        maskedLast4=acct.masked_last4,
        nickname=acct.nickname,
        balance=round(float(acct.balance), 2) if acct.balance is not None else None,
        balanceAsOf=acct.balance_as_of,
        creditLimit=round(float(acct.credit_limit), 2) if acct.credit_limit is not None else None,
        includeInBudget=acct.include_in_budget,
        includeInBalance=acct.include_in_balance,
        needsSetup=acct.needs_setup,
        active=acct.active,
        transactionCount=count,
        currentMonthSpend=round(max(0.0, spend), 2),
    )


def _get_owned_account(db: Session, user_id: int, account_ext_id: str) -> Account:
    row = (
        db.query(Account)
        .filter(Account.user_id == user_id, Account.external_id == account_ext_id)
        .first()
    )
    if row is None:
        raise ApiError(404, "Account not found")
    return row


@router.get("")
def list_accounts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """List all active & inactive accounts for the signed-in user with monthly spend."""
    accounts = (
        db.query(Account)
        .filter(Account.user_id == current_user.id)
        .order_by(Account.active.desc(), Account.id.asc())
        .all()
    )
    txns = db.query(Transaction).filter(Transaction.user_id == current_user.id).all()
    by_acct: dict[int, list[Transaction]] = {}
    for t in txns:
        if t.account_id is not None:
            by_acct.setdefault(t.account_id, []).append(t)
    return {
        "accounts": [serialize_account(a, by_acct.get(a.id, [])) for a in accounts],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a new bank account, credit card, or wallet (strictly last-4 masked)."""
    include_bal = (
        payload.includeInBalance
        if payload.includeInBalance is not None
        else (payload.accountType != "credit_card")
    )
    row = Account(
        external_id=f"acct-{secrets.token_hex(4)}",
        user_id=current_user.id,
        bank=payload.bank.strip(),
        account_type=payload.accountType,
        masked_last4=payload.maskedLast4,
        nickname=payload.nickname.strip(),
        balance=round(float(payload.balance), 2) if payload.balance is not None else None,
        balance_as_of=_now_as_of() if payload.balance is not None else None,
        credit_limit=round(float(payload.creditLimit), 2) if payload.creditLimit is not None else None,
        include_in_budget=payload.includeInBudget,
        include_in_balance=include_bal,
        needs_setup=False,
        active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "account": serialize_account(row, [])}


@router.patch("/{account_id}")
def update_account(
    account_id: str,
    payload: AccountUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Rename, configure type/last4/toggles, set manual balance, or dismiss new-account setup."""
    row = _get_owned_account(db, current_user.id, account_id)
    fields = payload.model_fields_set

    if "bank" in fields and payload.bank is not None:
        row.bank = payload.bank.strip()
    if "accountType" in fields and payload.accountType is not None:
        row.account_type = payload.accountType
        if payload.accountType == "credit_card" and "includeInBalance" not in fields:
            row.include_in_balance = False
    if "maskedLast4" in fields:
        row.masked_last4 = payload.maskedLast4
    if "nickname" in fields and payload.nickname is not None:
        row.nickname = payload.nickname.strip()
    if payload.clearBalance:
        row.balance = None
        row.balance_as_of = None
    elif "balance" in fields:
        row.balance = round(float(payload.balance), 2) if payload.balance is not None else None
        row.balance_as_of = _now_as_of() if payload.balance is not None else None
    if "creditLimit" in fields:
        row.credit_limit = round(float(payload.creditLimit), 2) if payload.creditLimit is not None else None
    if "includeInBudget" in fields and payload.includeInBudget is not None:
        row.include_in_budget = payload.includeInBudget
    if "includeInBalance" in fields and payload.includeInBalance is not None:
        row.include_in_balance = payload.includeInBalance
    if "needsSetup" in fields and payload.needsSetup is not None:
        row.needs_setup = payload.needsSetup
    if "active" in fields and payload.active is not None:
        row.active = payload.active

    db.commit()
    db.refresh(row)
    txns = db.query(Transaction).filter(Transaction.user_id == current_user.id, Transaction.account_id == row.id).all()
    return {"success": True, "account": serialize_account(row, txns)}


@router.post("/{target_id}/merge")
def merge_accounts(
    target_id: str,
    payload: AccountMergeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Merge duplicate source account transactions into target account and deactivate source."""
    if target_id == payload.sourceAccountId:
        raise ApiError(400, "Cannot merge an account into itself")
    target = _get_owned_account(db, current_user.id, target_id)
    source = _get_owned_account(db, current_user.id, payload.sourceAccountId)

    (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.account_id == source.id)
        .update({"account_id": target.id}, synchronize_session=False)
    )
    if target.masked_last4 is None and source.masked_last4 is not None:
        target.masked_last4 = source.masked_last4
    if target.balance is None and source.balance is not None:
        target.balance = source.balance
        target.balance_as_of = source.balance_as_of
    if target.credit_limit is None and source.credit_limit is not None:
        target.credit_limit = source.credit_limit

    source.active = False
    source.needs_setup = False
    target.needs_setup = False
    db.commit()
    db.refresh(target)
    txns = db.query(Transaction).filter(Transaction.user_id == current_user.id, Transaction.account_id == target.id).all()
    return {"success": True, "account": serialize_account(target, txns)}


@router.post("/{account_id}/deactivate")
def deactivate_account(
    account_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Soft-deactivate an account so it stops appearing in active lists and balance pools."""
    row = _get_owned_account(db, current_user.id, account_id)
    row.active = False
    row.needs_setup = False
    db.commit()
    db.refresh(row)
    txns = db.query(Transaction).filter(Transaction.user_id == current_user.id, Transaction.account_id == row.id).all()
    return {"success": True, "account": serialize_account(row, txns)}


@router.delete("/{account_id}")
def delete_account(
    account_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a connected account while preserving existing ledger transactions."""
    row = _get_owned_account(db, current_user.id, account_id)
    (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.account_id == row.id)
        .update({"account_id": None}, synchronize_session=False)
    )
    db.delete(row)
    db.commit()
    return {"success": True, "deletedId": account_id}
