"""Pydantic v2 request and response schemas for MoneyWise."""

import math
import re
from datetime import date as dt_date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.services.constants import INVESTMENT_ASSET_TYPES

AccountType = Literal["savings", "current", "credit_card", "wallet", "other"]
TransactionKind = Literal["expense", "income", "transfer"]


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "ok"
    environment: str
    database: str


class BudgetSplitsSchema(BaseModel):
    """50/30/20 allocation percentages."""

    needs: int = Field(default=50, ge=0, le=100)
    wants: int = Field(default=30, ge=0, le=100)
    savings: int = Field(default=20, ge=0, le=100)

    @model_validator(mode="after")
    def validate_total_100(self) -> "BudgetSplitsSchema":
        """Ensure Needs + Wants + Savings equals 100%."""
        if self.needs + self.wants + self.savings != 100:
            raise ValueError("Budget splits must total 100%")
        return self


class ProfileSchema(BaseModel):
    """User financial profile synced via /api/user/data."""

    profession: str = "Salaried"
    income: float = Field(ge=0)
    budgetSplits: BudgetSplitsSchema = Field(default_factory=BudgetSplitsSchema)
    bankingConnected: bool = False
    smsConsent: bool = True


class NotificationPreferencesSchema(BaseModel):
    """Notification settings."""

    overspend: bool = True
    renewal: bool = True
    goals: bool = True
    phoneNumber: str = ""


class PreferencesSchema(BaseModel):
    """User UI and notification preferences."""

    model_config = ConfigDict(extra="allow")

    notifications: NotificationPreferencesSchema = Field(default_factory=NotificationPreferencesSchema)
    darkMode: bool = False
    showTooltips: bool = False
    tourCompleted: bool = False
    hideBalance: bool = False
    warnedThresholds: dict[str, Any] = Field(default_factory=dict)


class AccountSchema(BaseModel):
    """Bank account, credit card, or wallet returned in API & UserDataResponse."""

    id: str
    bank: str
    accountType: AccountType = "savings"
    maskedLast4: str | None = None
    nickname: str
    balance: float | None = None
    balanceAsOf: str | None = None
    creditLimit: float | None = None
    includeInBudget: bool = True
    includeInBalance: bool = True
    needsSetup: bool = False
    active: bool = True
    transactionCount: int = 0
    currentMonthSpend: float = 0.0


class AccountCreateRequest(BaseModel):
    """Create a manually tracked account or credit card (last 4 digits only)."""

    bank: str = Field(min_length=1, max_length=64)
    accountType: AccountType = "savings"
    maskedLast4: str | None = None
    nickname: str = Field(min_length=1, max_length=64)
    balance: float | None = None
    creditLimit: float | None = Field(default=None, ge=0)
    includeInBudget: bool = True
    includeInBalance: bool | None = None

    @field_validator("maskedLast4")
    @classmethod
    def validate_last4_only(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not re.fullmatch(r"\d{4}", cleaned):
            raise ValueError("maskedLast4 must contain strictly the last 4 digits only")
        return cleaned


class AccountUpdateRequest(BaseModel):
    """Update account configuration, balance, toggles, or setup completion."""

    bank: str | None = Field(default=None, min_length=1, max_length=64)
    accountType: AccountType | None = None
    maskedLast4: str | None = None
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    balance: float | None = None
    clearBalance: bool = False
    creditLimit: float | None = Field(default=None, ge=0)
    includeInBudget: bool | None = None
    includeInBalance: bool | None = None
    needsSetup: bool | None = None
    active: bool | None = None

    @field_validator("maskedLast4")
    @classmethod
    def validate_last4_only(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not re.fullmatch(r"\d{4}", cleaned):
            raise ValueError("maskedLast4 must contain strictly the last 4 digits only")
        return cleaned


class AccountMergeRequest(BaseModel):
    """Merge duplicate sourceAccountId into the target account."""

    sourceAccountId: str = Field(min_length=1, max_length=64)


class FlipTransactionKindRequest(BaseModel):
    """Flip a transaction between transfer and expense/income (optimistically versioned)."""

    rowVersion: int = Field(ge=1)
    kind: TransactionKind
    bucket: str | None = None
    category: str | None = None


class ConfirmTransferRequest(BaseModel):
    """Confirm or dismiss a suggested own-account transfer pair."""

    suggestedPairId: str = Field(min_length=1, max_length=64)


class ExpenseSchema(BaseModel):
    """Transaction / expense payload matching original client contract."""

    model_config = ConfigDict(extra="allow")

    id: str | None = None
    ledgerId: str | None = None
    rowVersion: int | None = None
    amount: float = Field(gt=0)
    bucket: str
    category: str
    date: str
    note: str = ""
    type: Literal["debit", "credit"] = "debit"
    kind: TransactionKind = "expense"
    accountId: str | None = None
    accountLabel: str | None = None
    accountType: AccountType | None = None
    accountIncludeInBudget: bool = True
    transferPairId: str | None = None
    suggestedTransferPairId: str | None = None
    isRecurring: bool = False
    isInvestment: bool = False
    assetType: str = ""
    bank: str | None = None
    availableBalance: float | None = None
    timestamp: int | None = None
    dedupeKey: str | None = None

    @model_validator(mode="after")
    def validate_asset_type(self) -> "ExpenseSchema":
        """Reject non-finite amounts, invalid dates, or unknown asset types."""
        if not math.isfinite(float(self.amount)) or float(self.amount) <= 0:
            raise ValueError("Transaction amount must be a finite number greater than zero")
        try:
            dt_date.fromisoformat(str(self.date)[:10])
        except ValueError as exc:
            raise ValueError("Transaction date must be in YYYY-MM-DD format") from exc
        if len(self.note or "") > 500:
            self.note = (self.note or "")[:500]
        if self.isInvestment or self.assetType:
            if self.assetType not in INVESTMENT_ASSET_TYPES:
                allowed = ", ".join(INVESTMENT_ASSET_TYPES)
                raise ValueError(f"Unknown investment assetType '{self.assetType}'. Must be one of: {allowed}")
        return self


class InvestmentHoldingSchema(BaseModel):
    """Aggregated investment holding shape matching client getInvestmentHoldings()."""

    name: str
    type: str
    amount: float
    lastDate: str


class SubscriptionSchema(BaseModel):
    """Subscription payload matching original client contract."""

    id: str | None = None
    name: str
    cost: float = Field(gt=0)
    billingDate: int = Field(ge=1, le=31)
    lastUsedDate: str


class GoalSchema(BaseModel):
    """Savings goal payload matching original client contract."""

    id: str | None = None
    name: str
    target: float = Field(gt=0)
    linkedSplitPercent: int = Field(ge=1, le=100)
    createdAt: str


class LedgerRowRef(BaseModel):
    ledgerId: str = Field(min_length=32, max_length=32)
    rowVersion: int = Field(ge=1)


class LedgerCreate(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    expense: ExpenseSchema


class LedgerEdit(LedgerRowRef):
    expense: ExpenseSchema


class LedgerChanges(BaseModel):
    creates: list[LedgerCreate] = Field(default_factory=list)
    edits: list[LedgerEdit] = Field(default_factory=list)
    deletes: list[LedgerRowRef] = Field(default_factory=list)


class UserDataPayload(BaseModel):
    """Full user state contract preserved for /api/user/data."""

    profile: ProfileSchema | None = None
    expenses: list[ExpenseSchema] = Field(default_factory=list)
    investments: list[InvestmentHoldingSchema] = Field(default_factory=list)
    subscriptions: list[SubscriptionSchema] = Field(default_factory=list)
    goals: list[GoalSchema] = Field(default_factory=list)
    preferences: PreferencesSchema = Field(default_factory=PreferencesSchema)


class UserCapabilities(BaseModel):
    chat: bool
    chatConsentReceipt: str | None = None
    chatFreeRouting: bool = False
    chatTextMode: str = ""


class UserDataResponse(UserDataPayload):
    capabilities: UserCapabilities
    accounts: list[AccountSchema] = Field(default_factory=list)


class UserDataSyncResponse(BaseModel):
    """Response for POST /api/user/data."""

    success: bool = True
    message: str = "Finance data synced successfully"
    expenses: list[ExpenseSchema] | None = None


class UserDataWrite(UserDataPayload):
    ledgerChanges: LedgerChanges | None = None


class RegisterRequest(BaseModel):
    """User registration request."""

    username: str = ""
    email: str = ""
    password: str = ""


class LoginRequest(BaseModel):
    """User login request."""

    username: str = ""
    password: str = ""


class AuthResponse(BaseModel):
    """JWT authentication response."""

    success: bool = True
    username: str
    access_token: str
    token_type: str = "bearer"


class SingleTransactionRequest(BaseModel):
    """Legacy/direct single transaction add request matching POST /api/transaction/add."""

    amount: float | None = None
    type: str = ""
    category: str | None = None
    reason: str | None = None
    bank: str | None = None
    timestamp: int | None = None


class SingleTransactionResponse(BaseModel):
    """Response for POST /api/transaction/add."""

    success: bool = True
    message: str
    expense: ExpenseSchema


class IngestRequest(BaseModel):
    """Raw capture payload posted by the slim Android companion app."""

    raw_text: str = Field(min_length=1)
    source_type: Literal["sms", "notification"]
    sender_or_package: str = Field(min_length=1)
    timestamp: int
    capture_id: str = Field(min_length=1, max_length=64)
    category: str | None = None
