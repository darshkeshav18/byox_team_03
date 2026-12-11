"""Subscription merge, forgotten detection (>30 days), and upcoming renewal calculations."""

import calendar
import math
from datetime import date, datetime, timezone
from typing import Any


def _parse_date(date_str: str | None) -> date | None:
    if not date_str:
        return None
    try:
        return date.fromisoformat(str(date_str)[:10])
    except ValueError:
        return None


def _today_or_ref(reference_date: date | None) -> date:
    return reference_date or datetime.now(timezone.utc).date()


def merge_subscriptions(
    subscriptions: list[dict[str, Any]],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> list[dict[str, Any]]:
    """Merge explicit subscriptions with current-month recurring/OTT ledger expenses."""
    ref = _today_or_ref(reference_date)
    merged: list[dict[str, Any]] = [
        {**sub, "isFromExpenses": False}
        for sub in subscriptions
    ]
    seen_names = {str(sub.get("name") or "").lower() for sub in merged}

    for exp in expenses:
        if exp.get("kind") == "transfer" or exp.get("bucket") == "Transfer":
            continue
        if exp.get("accountIncludeInBudget") is False:
            continue
        parsed = _parse_date(exp.get("date"))
        if parsed is None or parsed.year != ref.year or parsed.month != ref.month:
            continue
        note = str(exp.get("note") or "")
        is_sub_like = (
            bool(exp.get("isRecurring"))
            or exp.get("category") == "OTT Subscriptions"
            or "subscription" in note.lower()
        )
        if not is_sub_like:
            continue

        name = note or str(exp.get("category") or "Subscription")
        if name.startswith("Subscription: "):
            name = name[len("Subscription: ") :]
        if name.startswith("AutoSMS: "):
            name = name[len("AutoSMS: ") :]

        if name.lower() not in seen_names:
            seen_names.add(name.lower())
            merged.append({
                "id": exp.get("id"),
                "name": name,
                "cost": float(exp.get("amount") or 0),
                "billingDate": parsed.day,
                "lastUsedDate": str(exp.get("date") or ""),
                "isFromExpenses": True,
            })

    return merged


def days_until_renewal(billing_day: int, reference_date: date | None = None) -> int:
    """Calculate days left until the next occurrence of billing_day."""
    ref = _today_or_ref(reference_date)
    days_in_month = calendar.monthrange(ref.year, ref.month)[1]
    if billing_day >= ref.day:
        return billing_day - ref.day
    return (days_in_month - ref.day) + billing_day


def compute_subscriptions_summary(
    subscriptions: list[dict[str, Any]],
    expenses: list[dict[str, Any]],
    wants_budget: float = 0.0,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute merged subscription cards, monthly drain, forgotten count, and next renewal."""
    ref = _today_or_ref(reference_date)
    merged = merge_subscriptions(subscriptions, expenses, reference_date=ref)

    enriched: list[dict[str, Any]] = []
    forgotten_count = 0
    total_drain = 0.0

    for sub in merged:
        cost = float(sub.get("cost") or 0)
        total_drain += cost
        last_used = _parse_date(sub.get("lastUsedDate")) or ref
        days_unused = abs((ref - last_used).days)
        is_forgotten = days_unused > 30
        if is_forgotten:
            forgotten_count += 1

        days_left = days_until_renewal(int(sub.get("billingDate") or 1), reference_date=ref)
        enriched.append({
            **sub,
            "cost": cost,
            "isForgotten": is_forgotten,
            "daysUntilRenewal": days_left,
        })

    upcoming = sorted(enriched, key=lambda s: s["daysUntilRenewal"])
    next_renewal = (
        {
            "name": upcoming[0]["name"],
            "cost": upcoming[0]["cost"],
            "daysLeft": upcoming[0]["daysUntilRenewal"],
        }
        if upcoming
        else None
    )

    wants_pct = round((total_drain / wants_budget) * 100.0) if wants_budget > 0 else 0
    if wants_budget > 0:
        wants_pct = int(math.floor(((total_drain / wants_budget) * 100.0) + 0.5))

    return {
        "subscriptions": enriched,
        "monthlyDrain": round(total_drain, 2),
        "wantsBudgetPercent": wants_pct,
        "forgottenCount": forgotten_count,
        "nextRenewal": next_renewal,
        "upcomingWithin3Days": [
            {"name": s["name"], "cost": s["cost"], "daysLeft": s["daysUntilRenewal"]}
            for s in upcoming
            if s["daysUntilRenewal"] <= 3
        ],
    }
