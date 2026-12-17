"""Normalized SQLAlchemy ORM models for MoneyWise."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class ChatConsent(Base):
    __tablename__ = "chat_consents"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    receipt: Mapped[str] = mapped_column(String(32), default=lambda: uuid4().hex)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ChatSearchProgress(Base):
    __tablename__ = "chat_search_progress"

    user_id: Mapped[int] = mapped_column(ForeignKey("chat_consents.user_id", ondelete="CASCADE"), primary_key=True)
    last_transaction_id: Mapped[int] = mapped_column(Integer, default=0)


class ChatSearchDocument(Base):
    __tablename__ = "chat_search_documents"
    __table_args__ = (
        UniqueConstraint("user_id", "ledger_id", name="uq_chat_search_owner_ledger"),
        Index("ix_chat_search_owner_merchant", "user_id", "merchant"),
    )

    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("chat_consents.user_id", ondelete="CASCADE"))
    ledger_id: Mapped[str] = mapped_column(String(32))
    source_version: Mapped[int] = mapped_column(Integer)
    merchant: Mapped[str | None] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(200))
    keywords: Mapped[str] = mapped_column(Text)


class ChatUsage(Base):
    __tablename__ = "chat_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16), default="chat")
    cost_microusd: Mapped[int] = mapped_column(Integer, default=0)
    tools_used: Mapped[str] = mapped_column(Text, default="")
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)


class User(Base):
    """Registered user account."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    username_lower: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    profile: Mapped["UserProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    preferences: Mapped["UserPreferences | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    goals: Mapped[list["SavingsGoal"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    threshold_warnings: Mapped[list["BudgetThresholdWarning"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    accounts: Mapped[list["Account"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserProfile(Base):
    """User onboarding and 50/30/20 allocation settings."""

    __tablename__ = "user_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    profession: Mapped[str] = mapped_column(String(64), default="Salaried", nullable=False)
    income: Mapped[float] = mapped_column(Float, default=50000.0, nullable=False)
    needs_split: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    wants_split: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    savings_split: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    banking_connected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sms_consent: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="profile")


class UserPreferences(Base):
    """Notification, theme, privacy, and tour preferences."""

    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    notify_overspend: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_renewal: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_goals: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    dark_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    show_tooltips: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tour_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hide_balance: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_warned_month: Mapped[str | None] = mapped_column(String(7), nullable=True)

    user: Mapped["User"] = relationship(back_populates="preferences")


class BudgetThresholdWarning(Base):
    """Tracks per-month, per-bucket threshold notifications already emitted."""

    __tablename__ = "budget_threshold_warnings"
    __table_args__ = (
        UniqueConstraint("user_id", "month_key", "bucket", "threshold_pct", name="uq_user_month_bucket_pct"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    month_key: Mapped[str] = mapped_column(String(7), index=True, nullable=False)
    bucket: Mapped[str] = mapped_column(String(16), nullable=False)
    threshold_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped["User"] = relationship(back_populates="threshold_warnings")


class Account(Base):
    """Connected or manually tracked bank account, credit card, or wallet."""

    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "external_id", name="uq_account_user_ext_id"),
        Index("ix_accounts_user_bank_last4", "user_id", "bank", "masked_last4"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    bank: Mapped[str] = mapped_column(String(64), nullable=False)
    account_type: Mapped[str] = mapped_column(String(24), default="savings", server_default="savings", nullable=False)
    masked_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False)
    balance: Mapped[float | None] = mapped_column(Float, nullable=True)
    balance_as_of: Mapped[str | None] = mapped_column(String(32), nullable=True)
    credit_limit: Mapped[float | None] = mapped_column(Float, nullable=True)
    include_in_budget: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    include_in_balance: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    needs_setup: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="accounts")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="account")


class Transaction(Base):
    """Financial transaction (expense, income credit, or transfer)."""

    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("user_id", "capture_id", name="uq_user_capture_id"),
        UniqueConstraint("user_id", "ledger_id", name="uq_user_ledger_id"),
        UniqueConstraint("user_id", "create_key", name="uq_user_ledger_create_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    ledger_id: Mapped[str] = mapped_column(String(32), default=lambda: uuid4().hex, nullable=False)
    create_key: Mapped[str | None] = mapped_column(String(64))
    row_version: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)
    __mapper_args__ = {"version_id_col": row_version}
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    txn_type: Mapped[str] = mapped_column(String(16), default="debit", nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="expense", server_default="expense", nullable=False)
    bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    txn_date: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_investment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    asset_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    bank: Mapped[str | None] = mapped_column(String(64), nullable=True)
    available_balance: Mapped[float | None] = mapped_column(Float, nullable=True)
    transfer_pair_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    suggested_transfer_pair_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    capture_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    timestamp_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped["User"] = relationship(back_populates="transactions")
    account: Mapped["Account | None"] = relationship(back_populates="transactions")
    capture_aliases: Mapped[list["CaptureAlias"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )


class CaptureAlias(Base):
    """Maps every accepted or 5s-absorbed client capture_id to its surviving Transaction."""

    __tablename__ = "capture_aliases"
    __table_args__ = (
        UniqueConstraint("user_id", "capture_id", name="uq_capture_alias_user_capture"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    capture_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    transaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("transactions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    transaction: Mapped["Transaction"] = relationship(back_populates="capture_aliases")


class Subscription(Base):
    """Tracked recurring subscription."""

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    cost: Mapped[float] = mapped_column(Float, nullable=False)
    billing_date: Mapped[int] = mapped_column(Integer, nullable=False)
    last_used_date: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped["User"] = relationship(back_populates="subscriptions")


class SavingsGoal(Base):
    """Named savings goal linked to a percentage of the monthly savings split."""

    __tablename__ = "savings_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    target: Mapped[float] = mapped_column(Float, nullable=False)
    linked_split_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    created_date: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped["User"] = relationship(back_populates="goals")


class MerchantPreference(Base):
    """A category the user asked MoneyWise to remember for one merchant (Workstream B)."""

    __tablename__ = "merchant_preferences"
    __table_args__ = (UniqueConstraint("user_id", "merchant_key", name="uq_user_merchant_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    merchant_key: Mapped[str] = mapped_column(String(128), nullable=False)
    bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class ChatCategoryAction(Base):
    """Short-lived offers and committed category-change audit records."""

    __tablename__ = "chat_category_actions"
    __table_args__ = (Index("ix_chat_category_actions_owner_status", "user_id", "status"),)

    action_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ledger_id: Mapped[str] = mapped_column(String(32))
    row_version: Mapped[int] = mapped_column(Integer)
    receipt_hash: Mapped[str] = mapped_column(String(64))
    old_bucket: Mapped[str] = mapped_column(String(64))
    old_category: Mapped[str] = mapped_column(String(128))
    new_bucket: Mapped[str] = mapped_column(String(64))
    new_category: Mapped[str] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BugReport(Base):
    """User-submitted bug report stored safely for dashboard triage."""

    __tablename__ = "bug_reports"
    __table_args__ = (Index("ix_bug_reports_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reporter_username: Mapped[str] = mapped_column(String(64), default="anonymous", nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    page_path: Mapped[str] = mapped_column(String(120), default="/", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
