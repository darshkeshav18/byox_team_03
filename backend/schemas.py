"""Pydantic v2 request and response schemas for MoneyWise."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.services.constants import INVESTMENT_ASSET_TYPES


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
    darkMode: bool = True
    showTooltips: bool = True
    tourCompleted: bool = False
    hideBalance: bool = False
    warnedThresholds: dict[str, Any] = Field(default_factory=dict)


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
    isRecurring: bool = False
    isInvestment: bool = False
    assetType: str = ""
    bank: str | None = None
    timestamp: int | None = None
    dedupeKey: str | None = None

    @model_validator(mode="after")
    def validate_asset_type(self) -> "ExpenseSchema":
        """Reject unknown asset types when marking a transaction as an investment."""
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
    demoMode: bool = False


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
