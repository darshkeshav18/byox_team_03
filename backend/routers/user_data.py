"""User data sync routes (GET/POST /api/user/data) backed by normalized tables."""

import secrets

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from backend.database import get_db, get_settings
from backend.models import (
    Account,
    BudgetThresholdWarning,
    ChatConsent,
    SavingsGoal,
    Subscription,
    Transaction,
    User,
    UserPreferences,
    UserProfile,
)
from backend.routers.accounts import serialize_account
from backend.schemas import (
    BudgetSplitsSchema,
    ExpenseSchema,
    GoalSchema,
    InvestmentHoldingSchema,
    LedgerChanges,
    NotificationPreferencesSchema,
    PreferencesSchema,
    ProfileSchema,
    SubscriptionSchema,
    UserCapabilities,
    UserDataPayload,
    UserDataResponse,
    UserDataSyncResponse,
    UserDataWrite,
)
from backend.security import ApiError, get_current_user
from backend.services.budget_503020 import counts_as_spend
from backend.services.chat_access import can_use_chat, chat_text_mode, consent_matches_mode, uses_free_routing

router = APIRouter(prefix="/api/user", tags=["user-data"])
LEDGER_REFRESH = "Your ledger has changed. Please refresh and try again."


def _gen_id() -> str:
    """Generate a compact external ID matching frontend generateId()."""
    return secrets.token_hex(4)


def serialize_transaction(txn: Transaction, account: Account | None = None) -> ExpenseSchema:
    """Serialize a Transaction ORM row to the frontend ExpenseSchema shape."""
    extra: dict = {}
    if txn.bank is not None:
        extra["bank"] = txn.bank
    if txn.available_balance is not None:
        extra["availableBalance"] = txn.available_balance
    if txn.timestamp_ms is not None:
        extra["timestamp"] = txn.timestamp_ms
    if txn.dedupe_key is not None:
        extra["dedupeKey"] = txn.dedupe_key

    acct = account or txn.account
    kind_val = txn.kind or ("income" if txn.txn_type == "credit" else "expense")

    return ExpenseSchema(
        id=txn.external_id,
        ledgerId=txn.ledger_id,
        rowVersion=txn.row_version,
        amount=txn.amount,
        bucket=txn.bucket,
        category=txn.category,
        date=txn.txn_date,
        note=txn.note,
        type="credit" if txn.txn_type == "credit" else "debit",
        kind=kind_val if kind_val in ("expense", "income", "transfer") else "expense",
        accountId=acct.external_id if acct is not None else None,
        accountLabel=acct.nickname if acct is not None else None,
        accountType=acct.account_type if acct is not None else None,
        accountIncludeInBudget=bool(acct.include_in_budget) if acct is not None else True,
        transferPairId=txn.transfer_pair_id,
        suggestedTransferPairId=txn.suggested_transfer_pair_id,
        isRecurring=txn.is_recurring,
        isInvestment=txn.is_investment,
        assetType=txn.asset_type,
        **extra,
    )


def build_investment_holdings(transactions: list[Transaction], accounts_by_id: dict[int, Account] | None = None) -> list[InvestmentHoldingSchema]:
    """Aggregate Savings investment transactions into InvestmentHoldingSchema list."""
    holdings: dict[tuple[str, str], dict] = {}
    for txn in transactions:
        acct = accounts_by_id.get(txn.account_id) if (accounts_by_id and txn.account_id) else txn.account
        if txn.kind == "transfer" or txn.bucket == "Transfer":
            continue
        if acct is not None and not acct.include_in_budget:
            continue
        if txn.bucket == "Savings" and txn.is_investment:
            asset_type = txn.asset_type or "Others"
            name = txn.note.strip() if txn.note and txn.note.strip() else asset_type
            key = (asset_type, name)
            if key not in holdings:
                holdings[key] = {
                    "name": name,
                    "type": asset_type,
                    "amount": 0.0,
                    "lastDate": txn.txn_date,
                }
            holdings[key]["amount"] += float(txn.amount)
            if txn.txn_date > holdings[key]["lastDate"]:
                holdings[key]["lastDate"] = txn.txn_date

    return [InvestmentHoldingSchema(**item) for item in holdings.values()]


def _reassemble_warned_thresholds(warnings: list[BudgetThresholdWarning]) -> dict:
    """Reassemble relational warning rows into preferences.warnedThresholds structure."""
    result: dict[str, dict[str, dict[str, bool]]] = {}
    for w in warnings:
        month_dict = result.setdefault(w.month_key, {})
        bucket_dict = month_dict.setdefault(w.bucket, {})
        bucket_dict[str(w.threshold_pct)] = True
    return result


@router.get("/data", response_model=UserDataResponse)
def get_user_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserDataResponse:
    """Fetch and reassemble the authenticated user's normalized finance data."""
    profile_row = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    prefs_row = db.query(UserPreferences).filter(UserPreferences.user_id == current_user.id).first()
    txns = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id)
        .order_by(Transaction.id.asc())
        .all()
    )
    subs = (
        db.query(Subscription)
        .filter(Subscription.user_id == current_user.id)
        .order_by(Subscription.id.asc())
        .all()
    )
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id)
        .order_by(SavingsGoal.id.asc())
        .all()
    )
    warnings = (
        db.query(BudgetThresholdWarning)
        .filter(BudgetThresholdWarning.user_id == current_user.id)
        .all()
    )
    accts = (
        db.query(Account)
        .filter(Account.user_id == current_user.id)
        .order_by(Account.active.desc(), Account.id.asc())
        .all()
    )
    accts_by_id = {a.id: a for a in accts}
    txns_by_acct: dict[int, list[Transaction]] = {}
    for t in txns:
        if t.account_id is not None:
            txns_by_acct.setdefault(t.account_id, []).append(t)

    profile_out = None
    if profile_row is not None:
        profile_out = ProfileSchema(
            profession=profile_row.profession,
            income=profile_row.income,
            budgetSplits=BudgetSplitsSchema(
                needs=profile_row.needs_split,
                wants=profile_row.wants_split,
                savings=profile_row.savings_split,
            ),
            bankingConnected=profile_row.banking_connected,
            smsConsent=profile_row.sms_consent,
        )

    prefs_out = PreferencesSchema(
        notifications=NotificationPreferencesSchema(
            overspend=prefs_row.notify_overspend if prefs_row else True,
            renewal=prefs_row.notify_renewal if prefs_row else True,
            goals=prefs_row.notify_goals if prefs_row else True,
            phoneNumber=prefs_row.phone_number if prefs_row else "",
        ),
        darkMode=prefs_row.dark_mode if prefs_row else False,
        showTooltips=prefs_row.show_tooltips if prefs_row else False,
        tourCompleted=prefs_row.tour_completed if prefs_row else False,
        hideBalance=prefs_row.hide_balance if prefs_row else False,
        warnedThresholds=_reassemble_warned_thresholds(warnings),
    )

    chat_enabled = can_use_chat(current_user)
    consent = db.get(ChatConsent, current_user.id) if chat_enabled else None
    settings = get_settings()
    receipt = consent.receipt if consent and consent_matches_mode(consent.receipt, settings, current_user) else None
    return UserDataResponse(
        capabilities=UserCapabilities(
            chat=chat_enabled, chatConsentReceipt=receipt, chatFreeRouting=uses_free_routing(settings),
            chatTextMode=chat_text_mode(current_user, settings) if chat_enabled else "",
        ),
        profile=profile_out,
        expenses=[serialize_transaction(t, accts_by_id.get(t.account_id)) for t in txns],
        accounts=[serialize_account(a, txns_by_acct.get(a.id, [])) for a in accts],
        investments=build_investment_holdings(txns, accts_by_id),
        subscriptions=[
            SubscriptionSchema(
                id=s.external_id,
                name=s.name,
                cost=s.cost,
                billingDate=s.billing_date,
                lastUsedDate=s.last_used_date,
            )
            for s in subs
        ],
        goals=[
            GoalSchema(
                id=g.external_id,
                name=g.name,
                target=g.target,
                linkedSplitPercent=g.linked_split_percent,
                createdAt=g.created_date,
            )
            for g in goals
        ],
        preferences=prefs_out,
    )


def _ledger_fields(expense: ExpenseSchema, owned_accounts: dict[str, Account] | None = None) -> dict:
    kind_val = expense.kind
    if "kind" not in expense.model_fields_set:
        if expense.bucket == "Transfer":
            kind_val = "transfer"
        elif expense.type == "credit":
            kind_val = "income"
        else:
            kind_val = "expense"

    fields: dict = {
        "amount": expense.amount,
        "txn_type": expense.type,
        "kind": kind_val,
        "bucket": expense.bucket,
        "category": expense.category,
        "txn_date": expense.date,
        "note": expense.note,
        "is_recurring": expense.isRecurring,
        "is_investment": expense.isInvestment,
        "asset_type": expense.assetType,
    }
    if "accountId" in expense.model_fields_set:
        if expense.accountId is None or expense.accountId == "":
            fields["account_id"] = None
        elif owned_accounts is not None:
            acct = owned_accounts.get(expense.accountId)
            if acct is None:
                raise ApiError(404, "Account not found")
            fields["account_id"] = acct.id
    return fields


def apply_versioned_ledger_fields(row: Transaction, version: int, fields: dict) -> None:
    if row.row_version != version:
        raise ApiError(409, LEDGER_REFRESH)
    for name, value in fields.items():
        setattr(row, name, value)


def _apply_ledger_changes(db: Session, user_id: int, changes: LedgerChanges) -> None:
    refs = [*changes.edits, *changes.deletes]
    ids = {ref.ledgerId for ref in refs}
    keys = {entry.key for entry in changes.creates}
    if len(ids) != len(refs) or len(keys) != len(changes.creates):
        raise ApiError(400, "Each transaction can be changed only once per save")
    ledger = db.query(Transaction).filter(Transaction.user_id == user_id)
    rows = {row.ledger_id: row for row in ledger.filter(Transaction.ledger_id.in_(ids))} if ids else {}
    if any(ref.ledgerId not in rows or rows[ref.ledgerId].row_version != ref.rowVersion for ref in refs):
        raise ApiError(409, LEDGER_REFRESH)
    owned_accounts = {
        a.external_id: a
        for a in db.query(Account).filter(Account.user_id == user_id).all()
    }
    for entry in changes.edits:
        apply_versioned_ledger_fields(rows[entry.ledgerId], entry.rowVersion, _ledger_fields(entry.expense, owned_accounts))
    for entry in changes.deletes:
        db.delete(rows[entry.ledgerId])
    existing = {
        row.create_key: row for row in ledger.filter(Transaction.create_key.in_(keys))
    } if keys else {}
    for entry in changes.creates:
        fields = _ledger_fields(entry.expense, owned_accounts)
        if entry.key in existing:
            if any(getattr(existing[entry.key], name) != value for name, value in fields.items()):
                raise ApiError(409, LEDGER_REFRESH)
            continue
        db.add(Transaction(
            user_id=user_id, external_id=_gen_id(), create_key=entry.key, source_type="web",
            **fields,
        ))


@router.post("/data", response_model=UserDataSyncResponse, response_model_exclude_unset=True)
def sync_user_data(
    payload: UserDataWrite,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserDataSyncResponse:
    """Split and persist synced user state into normalized SQLAlchemy tables."""
    fields_set = payload.model_fields_set
    if "expenses" in fields_set:
        raise ApiError(409, "Please refresh MoneyWise before saving ledger changes.")
    if payload.ledgerChanges is not None:
        _apply_ledger_changes(db, current_user.id, payload.ledgerChanges)

    if "profile" in fields_set:
        existing_profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
        if payload.profile is None:
            if existing_profile is not None:
                db.delete(existing_profile)
        else:
            p = payload.profile
            if existing_profile is None:
                existing_profile = UserProfile(user_id=current_user.id)
                db.add(existing_profile)
            existing_profile.profession = p.profession
            existing_profile.income = p.income
            existing_profile.needs_split = p.budgetSplits.needs
            existing_profile.wants_split = p.budgetSplits.wants
            existing_profile.savings_split = p.budgetSplits.savings
            existing_profile.banking_connected = p.bankingConnected
            existing_profile.sms_consent = p.smsConsent

    if "subscriptions" in fields_set:
        db.query(Subscription).filter(Subscription.user_id == current_user.id).delete()
        for sub in payload.subscriptions:
            db.add(
                Subscription(
                    external_id=sub.id or _gen_id(),
                    user_id=current_user.id,
                    name=sub.name,
                    cost=sub.cost,
                    billing_date=sub.billingDate,
                    last_used_date=sub.lastUsedDate,
                )
            )

    if "goals" in fields_set:
        db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).delete()
        for goal in payload.goals:
            db.add(
                SavingsGoal(
                    external_id=goal.id or _gen_id(),
                    user_id=current_user.id,
                    name=goal.name,
                    target=goal.target,
                    linked_split_percent=goal.linkedSplitPercent,
                    created_date=goal.createdAt,
                )
            )

    if "preferences" in fields_set:
        pr = payload.preferences
        prefs_row = db.query(UserPreferences).filter(UserPreferences.user_id == current_user.id).first()
        if prefs_row is None:
            prefs_row = UserPreferences(user_id=current_user.id)
            db.add(prefs_row)
        prefs_row.notify_overspend = pr.notifications.overspend
        prefs_row.notify_renewal = pr.notifications.renewal
        prefs_row.notify_goals = pr.notifications.goals
        prefs_row.phone_number = pr.notifications.phoneNumber
        prefs_row.dark_mode = pr.darkMode
        prefs_row.show_tooltips = pr.showTooltips
        prefs_row.tour_completed = pr.tourCompleted
        prefs_row.hide_balance = pr.hideBalance

        db.query(BudgetThresholdWarning).filter(BudgetThresholdWarning.user_id == current_user.id).delete()
        for month_key, buckets in (pr.warnedThresholds or {}).items():
            if not isinstance(buckets, dict):
                continue
            for bucket_name, thresholds in buckets.items():
                if not isinstance(thresholds, dict):
                    continue
                for pct_str, fired in thresholds.items():
                    if fired:
                        db.add(
                            BudgetThresholdWarning(
                                user_id=current_user.id,
                                month_key=str(month_key)[:7],
                                bucket=str(bucket_name)[:16],
                                threshold_pct=int(pct_str),
                            )
                        )

    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        if payload.ledgerChanges is None:
            raise
        raise ApiError(409, LEDGER_REFRESH) from None

    response = UserDataSyncResponse(success=True, message="Finance data synced successfully")
    if payload.ledgerChanges is not None:
        accts_by_id = {
            a.id: a for a in db.query(Account).filter(Account.user_id == current_user.id).all()
        }
        rows = (
            db.query(Transaction)
            .filter(Transaction.user_id == current_user.id)
            .order_by(Transaction.id)
        )
        response.expenses = [serialize_transaction(row, accts_by_id.get(row.account_id)) for row in rows]
    return response
