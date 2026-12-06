"""User data sync routes (GET/POST /api/user/data) backed by normalized tables."""

import secrets

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import (
    BudgetThresholdWarning,
    SavingsGoal,
    Subscription,
    Transaction,
    User,
    UserPreferences,
    UserProfile,
)
from backend.schemas import (
    BudgetSplitsSchema,
    ExpenseSchema,
    GoalSchema,
    InvestmentHoldingSchema,
    NotificationPreferencesSchema,
    PreferencesSchema,
    ProfileSchema,
    SubscriptionSchema,
    UserCapabilities,
    UserDataPayload,
    UserDataResponse,
    UserDataSyncResponse,
)
from backend.security import get_current_user
from backend.services.chat_access import can_use_chat

router = APIRouter(prefix="/api/user", tags=["user-data"])


def _gen_id() -> str:
    """Generate a compact external ID matching frontend generateId()."""
    return secrets.token_hex(4)


def serialize_transaction(txn: Transaction) -> ExpenseSchema:
    """Serialize a Transaction ORM row to the frontend ExpenseSchema shape."""
    extra: dict = {}
    if txn.bank is not None:
        extra["bank"] = txn.bank
    if txn.timestamp_ms is not None:
        extra["timestamp"] = txn.timestamp_ms
    if txn.dedupe_key is not None:
        extra["dedupeKey"] = txn.dedupe_key

    return ExpenseSchema(
        id=txn.external_id,
        amount=txn.amount,
        bucket=txn.bucket,
        category=txn.category,
        date=txn.txn_date,
        note=txn.note,
        type="credit" if txn.txn_type == "credit" else "debit",
        isRecurring=txn.is_recurring,
        isInvestment=txn.is_investment,
        assetType=txn.asset_type,
        **extra,
    )


def build_investment_holdings(transactions: list[Transaction]) -> list[InvestmentHoldingSchema]:
    """Aggregate Savings investment transactions into InvestmentHoldingSchema list."""
    holdings: dict[tuple[str, str], dict] = {}
    for txn in transactions:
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
        darkMode=prefs_row.dark_mode if prefs_row else True,
        showTooltips=prefs_row.show_tooltips if prefs_row else True,
        tourCompleted=prefs_row.tour_completed if prefs_row else False,
        hideBalance=prefs_row.hide_balance if prefs_row else False,
        warnedThresholds=_reassemble_warned_thresholds(warnings),
    )

    return UserDataResponse(
        capabilities=UserCapabilities(chat=can_use_chat(current_user)),
        profile=profile_out,
        expenses=[serialize_transaction(t) for t in txns],
        investments=build_investment_holdings(txns),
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


@router.post("/data", response_model=UserDataSyncResponse)
def sync_user_data(
    payload: UserDataPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserDataSyncResponse:
    """Split and persist synced user state into normalized SQLAlchemy tables."""
    fields_set = payload.model_fields_set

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

    if "expenses" in fields_set:
        db.query(Transaction).filter(Transaction.user_id == current_user.id).delete()
        for exp in payload.expenses:
            db.add(
                Transaction(
                    external_id=exp.id or _gen_id(),
                    user_id=current_user.id,
                    amount=exp.amount,
                    txn_type=exp.type,
                    bucket=exp.bucket,
                    category=exp.category,
                    txn_date=exp.date,
                    note=exp.note or "",
                    is_recurring=exp.isRecurring,
                    is_investment=exp.isInvestment,
                    asset_type=exp.assetType or "",
                    bank=exp.bank,
                    timestamp_ms=exp.timestamp,
                    dedupe_key=exp.dedupeKey,
                    source_type="web",
                )
            )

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

    db.commit()
    return UserDataSyncResponse(success=True, message="Finance data synced successfully")
