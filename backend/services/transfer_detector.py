"""Multi-account resolution, balance updates, CC bill pairing, and own-account transfer detection."""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.models import Account, Transaction
from backend.services.bank_parsers import ParsedTransaction

_OWN_TRANSFER_CUES_RE = re.compile(
    r"\b(?:self\s*transfer|own\s*account|internal\s*transfer|acct\s*transfer|imps|neft|rtgs)\b",
    re.IGNORECASE,
)


def _new_acct_ext_id() -> str:
    return f"acct-{secrets.token_hex(4)}"


def resolve_or_create_account_for_ingest(
    db: Session,
    *,
    user_id: int,
    parsed: ParsedTransaction,
    capture_dt: datetime,
) -> Account:
    """Resolve account by (user_id, bank, masked_last4) or create a new flagged account."""
    bank_norm = parsed.bank.strip()
    target_last4 = parsed.account_last4
    default_type = "credit_card" if parsed.is_card else "savings"

    user_accounts = (
        db.query(Account)
        .filter(Account.user_id == user_id, Account.active.is_(True))
        .order_by(Account.id.asc())
        .all()
    )

    matched: Account | None = None
    if target_last4:
        matched = next(
            (
                a
                for a in user_accounts
                if a.bank.lower() == bank_norm.lower() and (a.masked_last4 or "") == target_last4
            ),
            None,
        )
        if matched is None:
            # If user had a bank account without masked_last4 yet and matching card/deposit type, adopt its last4
            untagged_same_bank = next(
                (
                    a
                    for a in user_accounts
                    if a.bank.lower() == bank_norm.lower()
                    and not a.masked_last4
                    and (a.account_type == "credit_card") == parsed.is_card
                ),
                None,
            )
            if untagged_same_bank is not None:
                untagged_same_bank.masked_last4 = target_last4
                matched = untagged_same_bank
    else:
        # No last4 in SMS: match user's first active account for this bank & kind, or fallback default
        matched = next(
            (
                a
                for a in user_accounts
                if a.bank.lower() == bank_norm.lower()
                and (a.account_type == "credit_card") == parsed.is_card
            ),
            None,
        ) or next((a for a in user_accounts if a.bank.lower() == bank_norm.lower()), None)

    if matched is None:
        is_card = parsed.is_card
        label_suffix = f" **{target_last4}" if target_last4 else ""
        type_word = " Card" if is_card else ""
        matched = Account(
            external_id=_new_acct_ext_id(),
            user_id=user_id,
            bank=bank_norm,
            account_type=default_type,
            masked_last4=target_last4,
            nickname=f"{bank_norm}{type_word}{label_suffix}",
            balance=None,
            balance_as_of=None,
            credit_limit=parsed.card_limit if is_card else None,
            include_in_budget=True,
            # Credit cards don't represent cash deposit balance; deposit accounts default to included
            include_in_balance=not is_card,
            # Flag unseen bank+last4 discoveries so the UI prompts user once to name/configure
            needs_setup=bool(target_last4),
            active=True,
        )
        db.add(matched)
        db.flush()

    update_account_balance_from_ingest(matched, parsed=parsed, capture_dt=capture_dt)
    return matched


def update_account_balance_from_ingest(
    account: Account,
    *,
    parsed: ParsedTransaction,
    capture_dt: datetime,
) -> None:
    """Update account balance or credit limit using authoritative SMS Avl Bal when present."""
    as_of_str = capture_dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if parsed.card_limit is not None and account.account_type == "credit_card":
        account.credit_limit = float(parsed.card_limit)
        account.balance_as_of = as_of_str

    if parsed.available_balance is not None:
        account.balance = round(float(parsed.available_balance), 2)
        account.balance_as_of = as_of_str
        return

    # Only adjust an already-tracked deposit balance when SMS omitted Avl Bal; leave unknown None ("not tracked")
    if account.account_type != "credit_card" and account.balance is not None:
        delta = float(parsed.amount) if parsed.type == "credit" else -float(parsed.amount)
        account.balance = round(float(account.balance) + delta, 2)
        account.balance_as_of = as_of_str


def _within_window(txn_a: Transaction, txn_b: Transaction, *, max_hours: float) -> bool:
    if txn_a.timestamp_ms is not None and txn_b.timestamp_ms is not None:
        return abs(int(txn_a.timestamp_ms) - int(txn_b.timestamp_ms)) <= int(max_hours * 3600 * 1000)
    try:
        da = datetime.fromisoformat(str(txn_a.txn_date)[:10])
        db_ = datetime.fromisoformat(str(txn_b.txn_date)[:10])
        return abs((da - db_).days) <= max(1, int(max_hours // 24))
    except ValueError:
        return False


def detect_and_link_transfer_pair(
    db: Session,
    *,
    txn: Transaction,
    account: Account,
    parsed: ParsedTransaction,
) -> None:
    """Pair CC bill payments (bank debit <-> card credit) or own-account same-amount transfers."""
    if txn.account_id is None:
        return

    candidates = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == txn.user_id,
            Transaction.id != txn.id,
            Transaction.account_id.is_not(None),
            Transaction.account_id != txn.account_id,
            Transaction.amount == txn.amount,
            Transaction.txn_type == ("credit" if txn.txn_type == "debit" else "debit"),
            Transaction.transfer_pair_id.is_(None),
        )
        .order_by(Transaction.id.desc())
        .limit(20)
        .all()
    )
    if not candidates:
        return

    accts_by_id = {
        a.id: a
        for a in db.query(Account).filter(Account.user_id == txn.user_id).all()
    }

    # Case 1: Credit card bill payment pairing (48h settlement window)
    if txn.kind == "transfer" and txn.category == "Credit Card Payment":
        for other in candidates:
            if not _within_window(txn, other, max_hours=48.0):
                continue
            other_acct = accts_by_id.get(other.account_id)
            if other_acct is None:
                continue
            pair_involves_card = (
                account.account_type == "credit_card" or other_acct.account_type == "credit_card"
            )
            other_is_cc_transfer = other.kind == "transfer" and other.category == "Credit Card Payment"
            if pair_involves_card or other_is_cc_transfer:
                pair_id = f"pair-{secrets.token_hex(6)}"
                txn.transfer_pair_id = pair_id
                txn.suggested_transfer_pair_id = None
                other.transfer_pair_id = pair_id
                other.suggested_transfer_pair_id = None
                other.kind = "transfer"
                other.bucket = "Transfer"
                other.category = "Credit Card Payment"
                return

    # Case 2: If a card-payment credit arrives unmarked on a credit_card, match an earlier bank CC debit
    if account.account_type == "credit_card" and txn.txn_type == "credit" and not parsed.is_refund:
        for other in candidates:
            if other.kind == "transfer" and other.category == "Credit Card Payment" and _within_window(txn, other, max_hours=48.0):
                pair_id = f"pair-{secrets.token_hex(6)}"
                txn.kind = "transfer"
                txn.bucket = "Transfer"
                txn.category = "Credit Card Payment"
                txn.transfer_pair_id = pair_id
                other.transfer_pair_id = pair_id
                return

    # Case 3: Own-account deposit transfers (same amount debit on Acct A & credit on Acct B)
    for other in candidates:
        other_acct = accts_by_id.get(other.account_id)
        if other_acct is None or account.account_type == "credit_card" or other_acct.account_type == "credit_card":
            continue
        if not _within_window(txn, other, max_hours=24.0):
            continue

        both_text = f"{txn.raw_text or ''} {txn.note or ''} {other.raw_text or ''} {other.note or ''}"
        has_explicit_cue = bool(_OWN_TRANSFER_CUES_RE.search(both_text))
        if (
            (account.masked_last4 and account.masked_last4 in (other.raw_text or ""))
            or (other_acct.masked_last4 and other_acct.masked_last4 in (txn.raw_text or ""))
        ):
            has_explicit_cue = True

        # Exact-amount pair within 10 minutes + transfer cue = confident own-account transfer
        tight_match = _within_window(txn, other, max_hours=10 / 60.0)
        if has_explicit_cue and tight_match:
            pair_id = f"pair-{secrets.token_hex(6)}"
            for side in (txn, other):
                side.kind = "transfer"
                side.bucket = "Transfer"
                side.category = "Transfer"
                side.transfer_pair_id = pair_id
                side.suggested_transfer_pair_id = None
            return

        # Otherwise leave as expense/income and mark as suggested pair for user confirmation
        sug_id = f"sug-{secrets.token_hex(6)}"
        txn.suggested_transfer_pair_id = sug_id
        other.suggested_transfer_pair_id = sug_id
        return
