"""Atomic request limits across assistant workers."""

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.database import Settings
from backend.models import ChatConsent, ChatUsage
from backend.security import ApiError

IST = timezone(timedelta(hours=5, minutes=30), "IST")
BUSY_MESSAGE = "The assistant is busy. Please try again later."
FREE_GEMINI_KIND = "free_gemini"
HYBRID_PROVIDER_KIND = "chat_model"
PROVIDER_KINDS = (FREE_GEMINI_KIND, HYBRID_PROVIDER_KIND)


def reserve_slot(
    db: Session, user_id: int, settings: Settings, *,
    cost: int = 0, kind: str = "chat", receipt: str | None = None,
    apply_global_chat_limit: bool = True,
    provider_minute_limit: int = 10, reserve_margin: int = 0,
) -> int:
    # Release the read transaction from authentication before taking the write lock.
    db.rollback()
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    else:
        db.execute(text("SET LOCAL lock_timeout = '2s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(57765003)"))

    now = datetime.now(timezone.utc)
    midnight = datetime.combine(now.astimezone(IST).date(), time.min, IST)
    month = midnight.replace(day=1)
    if receipt is not None:
        consent = db.get(ChatConsent, user_id)
        if consent is None or consent.receipt != receipt:
            db.rollback()
            raise ApiError(403, "Confirm your consent before using the AI Assistant")
    elif kind in {"embedding", *PROVIDER_KINDS}:
        db.rollback()
        raise ApiError(403, "Consent is required for AI processing")

    count_chat = select(func.count()).select_from(ChatUsage).where(ChatUsage.kind == "chat")
    today = count_chat.where(
        ChatUsage.created_at >= midnight.astimezone(timezone.utc),
    )
    user = ChatUsage.user_id == user_id
    recent = count_chat.where(
        user, ChatUsage.created_at > now - timedelta(minutes=1),
    )
    rate_limited = kind == "chat" and (
        db.scalar(recent) >= settings.chat_minute_user_limit
        or db.scalar(today.where(user)) >= settings.chat_daily_user_limit
        or (apply_global_chat_limit and db.scalar(today) >= settings.chat_daily_global_limit)
    )
    if kind in PROVIDER_KINDS:
        # A rolling day stays within a daily provider quota across timezone resets.
        count_calls = select(func.count()).select_from(ChatUsage).where(
            ChatUsage.kind == kind, ChatUsage.created_at > now - timedelta(days=1),
        )
        minute_calls = count_calls.where(ChatUsage.created_at > now - timedelta(minutes=1))
        rate_limited = (
            db.scalar(count_calls) >= min(10, settings.chat_daily_global_limit) - reserve_margin
            or db.scalar(minute_calls) >= provider_minute_limit - reserve_margin
        )
    spent = select(func.coalesce(func.sum(ChatUsage.cost_microusd), 0))
    daily_cap = settings.chat_daily_cost_microusd if kind in {"chat", FREE_GEMINI_KIND} else settings.embedding_daily_cost_microusd
    cost_limited = cost > 0 and (
        db.scalar(spent.where(ChatUsage.kind.in_({"chat", FREE_GEMINI_KIND} if kind in {"chat", FREE_GEMINI_KIND} else {kind}), ChatUsage.created_at >= midnight.astimezone(timezone.utc))) + cost > daily_cap
        or db.scalar(spent.where(ChatUsage.created_at >= month.astimezone(timezone.utc))) + cost > settings.ai_monthly_cost_microusd
    )
    if rate_limited or cost_limited:
        db.rollback()
        raise ApiError(429, BUSY_MESSAGE)

    usage = ChatUsage(user_id=user_id, created_at=now, status="reserved", kind=kind, cost_microusd=cost)
    db.add(usage)
    db.flush()
    usage_id = usage.id
    db.commit()
    return usage_id
