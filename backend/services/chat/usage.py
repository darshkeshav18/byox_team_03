"""Atomic request limits across assistant workers."""

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.database import Settings
from backend.models import ChatUsage
from backend.security import ApiError

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def reserve_slot(db: Session, user_id: int, settings: Settings) -> int:
    # Release the read transaction from authentication before taking the write lock.
    db.rollback()
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    else:
        db.execute(text("SET LOCAL lock_timeout = '2s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(57765003)"))

    now = datetime.now(timezone.utc)
    midnight = datetime.combine(now.astimezone(IST).date(), time.min, IST)
    today = select(func.count()).select_from(ChatUsage).where(
        ChatUsage.created_at >= midnight.astimezone(timezone.utc),
    )
    user = ChatUsage.user_id == user_id
    recent = select(func.count()).select_from(ChatUsage).where(
        user, ChatUsage.created_at > now - timedelta(minutes=1),
    )
    limit_message = None
    if db.scalar(recent) >= settings.chat_minute_user_limit:
        limit_message = "Please wait a minute before sending another message"
    elif db.scalar(today.where(user)) >= settings.chat_daily_user_limit:
        limit_message = "Daily chat limit reached. Try again tomorrow"
    elif db.scalar(today) >= settings.chat_daily_global_limit:
        limit_message = "Today's demo chat limit has been reached. Try again tomorrow"
    if limit_message:
        db.rollback()
        raise ApiError(429, limit_message)

    usage = ChatUsage(user_id=user_id, created_at=now, status="reserved")
    db.add(usage)
    db.flush()
    usage_id = usage.id
    db.commit()
    return usage_id
