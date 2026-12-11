"""Financial Health Score (0-100) weighted calculator & 6-month trend engine.

Mirrored 1:1 in `frontend/src/lib/healthScore.js` so offline Guest Mode and
server analytics produce identical scores, grades, factor breakdowns, and trends.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from statistics import median
from typing import Any

from backend.services.budget_503020 import (
    compute_dashboard_summary,
    compute_monthly_spent,
    counts_as_spend,
    js_round,
)
from backend.services.subscriptions import merge_subscriptions

IST = timezone(timedelta(hours=5, minutes=30))

FACTOR_WEIGHTS = {
    "savingsRate": 0.30,
    "bucketCompliance": 0.25,
    "spendVolatility": 0.15,
    "subscriptionBloat": 0.15,
    "anomalyControl": 0.15,
}


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _month_offset(ref: date, offset: int) -> date:
    year, month = divmod(ref.year * 12 + ref.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def _month_txns(expenses: list[dict[str, Any]], ref: date) -> list[dict[str, Any]]:
    prefix = f"{ref.year:04d}-{ref.month:02d}"
    return [e for e in expenses if str(e.get("date") or "").startswith(prefix)]


def _score_grade(score: int) -> str:
    if score >= 80:
        return "Strong"
    if score >= 60:
        return "Steady"
    if score >= 40:
        return "Fair"
    return "Needs Attention"


def score_single_month(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    subscriptions: list[dict[str, Any]],
    ref: date,
) -> dict[str, Any]:
    """Compute weighted 0-100 financial health score and 5 factor sub-scores for one month."""
    summary = compute_dashboard_summary(profile, expenses, reference_date=ref)
    spent = compute_monthly_spent(expenses, reference_date=ref)
    eff_income = max(0.0, float(summary.get("effectiveIncome") or 0.0))
    splits = profile.get("budgetSplits") or {"needs": 50, "wants": 30, "savings": 20}

    # 1. Savings Rate (30%): actual savings % vs user's target savings split (floor 10%)
    target_savings_pct = max(10.0, float(splits.get("savings", 20)))
    if eff_income > 0:
        actual_savings_pct = (spent.get("Savings", 0.0) / eff_income) * 100.0
        savings_score = _clamp((actual_savings_pct / target_savings_pct) * 100.0)
    else:
        savings_score = 0.0

    # 2. Bucket Compliance (25%): Needs & Wants adherence + penalty for Uncategorized spend rows
    buckets_summary = summary.get("buckets") or {}
    needs_budget = float((buckets_summary.get("Needs") or {}).get("targetLimit") or 0.0)
    wants_budget = float((buckets_summary.get("Wants") or {}).get("targetLimit") or 0.0)
    needs_over = max(0.0, (spent.get("Needs", 0.0) - needs_budget) / needs_budget) if needs_budget > 0 else 0.0
    wants_over = max(0.0, (spent.get("Wants", 0.0) - wants_budget) / wants_budget) if wants_budget > 0 else 0.0
    month_rows = _month_txns(expenses, ref)
    month_debits = [e for e in month_rows if counts_as_spend(e)]
    uncat_count = sum(
        1 for e in month_debits if e.get("bucket") == "Uncategorized" or e.get("category") == "Uncategorized"
    )
    uncat_penalty = min(20.0, (uncat_count / len(month_debits)) * 30.0) if month_debits else 0.0
    compliance_score = _clamp(100.0 - (needs_over * 90.0) - (wants_over * 75.0) - uncat_penalty)

    # 3. Spend Volatility (15%): Coefficient of variation across non-rent/EMI daily spend totals
    daily_totals: dict[str, float] = {}
    for row in month_debits:
        if row.get("bucket") == "Savings" or row.get("category") in ("Rent", "EMI"):
            continue
        day_key = str(row.get("date") or "")[:10]
        daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("amount") or 0.0)
    daily_vals = list(daily_totals.values())
    if len(daily_vals) <= 1:
        volatility_score = 80.0
    else:
        mean_val = sum(daily_vals) / len(daily_vals)
        if mean_val <= 0:
            volatility_score = 80.0
        else:
            variance = sum((v - mean_val) ** 2 for v in daily_vals) / len(daily_vals)
            cv = math.sqrt(variance) / mean_val
            # CV <= 0.35 -> 100, CV >= 1.85 -> 20
            volatility_score = _clamp(100.0 - max(0.0, (cv - 0.35) / 1.5) * 80.0)

    # 4. Subscription Bloat (15%): Monthly recurring cost % of income + >30d unused penalty
    merged_subs = merge_subscriptions(subscriptions, expenses, reference_date=ref)
    total_sub_cost = sum(float(s.get("cost") or 0.0) for s in merged_subs)
    forgotten_count = 0
    for s in merged_subs:
        try:
            last_used = date.fromisoformat(str(s.get("lastUsedDate") or "")[:10])
            if (ref - last_used).days > 30:
                forgotten_count += 1
        except ValueError:
            pass
    if eff_income > 0:
        sub_pct = (total_sub_cost / eff_income) * 100.0
        bloat_base = 100.0 - max(0.0, (sub_pct - 5.0) * 4.5)
    else:
        bloat_base = 70.0 if total_sub_cost == 0 else 40.0
    bloat_score = _clamp(bloat_base - (forgotten_count * 10.0))

    # 5. Anomaly Control (15%): Discretionary debits > max(2.5 * median, 2000)
    discretionary_amounts = [
        float(r.get("amount") or 0.0)
        for r in month_debits
        if r.get("bucket") != "Savings" and r.get("category") not in ("Rent", "EMI") and float(r.get("amount") or 0.0) > 0
    ]
    if len(discretionary_amounts) < 3:
        anomaly_count = 0
        anomaly_score = 95.0
    else:
        med = median(discretionary_amounts)
        cutoff = max(2.5 * med, 2000.0)
        anomaly_count = sum(1 for amt in discretionary_amounts if amt > cutoff)
        anomaly_score = _clamp(100.0 - (anomaly_count * 22.0))

    total = js_round(
        savings_score * FACTOR_WEIGHTS["savingsRate"]
        + compliance_score * FACTOR_WEIGHTS["bucketCompliance"]
        + volatility_score * FACTOR_WEIGHTS["spendVolatility"]
        + bloat_score * FACTOR_WEIGHTS["subscriptionBloat"]
        + anomaly_score * FACTOR_WEIGHTS["anomalyControl"]
    )
    total = int(_clamp(total, 0, 100))

    factors = [
        {
            "key": "savingsRate",
            "label": "Savings Rate",
            "weight": 30,
            "score": js_round(savings_score),
            "detail": f"Saving against {int(target_savings_pct)}% goal",
        },
        {
            "key": "bucketCompliance",
            "label": "Bucket Compliance",
            "weight": 25,
            "score": js_round(compliance_score),
            "detail": f"{uncat_count} uncategorized row(s)" if uncat_count else "Needs & Wants within splits",
        },
        {
            "key": "spendVolatility",
            "label": "Spend Stability",
            "weight": 15,
            "score": js_round(volatility_score),
            "detail": "Consistent daily spending rhythm" if volatility_score >= 70 else "High day-to-day swings",
        },
        {
            "key": "subscriptionBloat",
            "label": "Subscription Load",
            "weight": 15,
            "score": js_round(bloat_score),
            "detail": f"{len(merged_subs)} recurring ({forgotten_count} unused 30d+)",
        },
        {
            "key": "anomalyControl",
            "label": "Outlier Control",
            "weight": 15,
            "score": js_round(anomaly_score),
            "detail": f"{anomaly_count} large spike(s) detected",
        },
    ]

    weakest = min(factors, key=lambda f: f["score"])
    return {
        "score": total,
        "grade": _score_grade(total),
        "factors": factors,
        "weakestFactor": weakest["label"],
        "hasActivity": len(month_debits) > 0,
    }


def compute_financial_health_score(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    subscriptions: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute current-month Health Score plus 6-month trend history."""
    today = reference_date or datetime.now(IST).date()
    current = score_single_month(profile, expenses, subscriptions, today)

    trend = []
    for offset in range(-5, 1):
        m_date = _month_offset(today, offset)
        eval_date = today if offset == 0 else m_date
        month_res = score_single_month(profile, expenses, subscriptions, eval_date)
        trend.append(
            {
                "month": m_date.strftime("%Y-%m"),
                "label": m_date.strftime("%b %y"),
                "score": month_res["score"],
                "hasActivity": month_res["hasActivity"],
            }
        )

    prev_active = [t["score"] for t in trend[:-1] if t["hasActivity"]]
    delta = (current["score"] - prev_active[-1]) if prev_active else 0

    return {
        "score": current["score"],
        "grade": current["grade"],
        "deltaVsPrevious": delta,
        "weakestFactor": current["weakestFactor"],
        "factors": current["factors"],
        "trend": trend,
        "referenceDate": today.isoformat(),
    }
