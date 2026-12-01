"""Core 50/30/20 budget math, goal progression, investment projections, and audit scoring."""

import calendar
import math
from datetime import date, datetime, timezone
from typing import Any

from backend.services.constants import INVESTMENT_ASSET_TYPES


def js_round(value: float) -> int:
    """Round half toward +infinity to match JavaScript Math.round() behavior exactly."""
    if value >= 0:
        return int(math.floor(value + 0.5))
    return int(math.ceil(value - 0.5))


def _parse_date(date_str: str | None) -> date | None:
    """Parse ISO YYYY-MM-DD (or prefix) date string safely."""
    if not date_str:
        return None
    try:
        return date.fromisoformat(str(date_str)[:10])
    except ValueError:
        return None


def _today_or_ref(reference_date: date | None) -> date:
    """Return reference_date or current UTC date."""
    return reference_date or datetime.now(timezone.utc).date()


def _is_same_month(date_str: str | None, ref: date) -> bool:
    """Return True if date_str falls in ref's year and month."""
    parsed = _parse_date(date_str)
    if parsed is None:
        return False
    return parsed.year == ref.year and parsed.month == ref.month


def get_current_month_expenses(expenses: list[dict[str, Any]], reference_date: date | None = None) -> list[dict[str, Any]]:
    """Return current-month non-credit transactions."""
    ref = _today_or_ref(reference_date)
    return [
        exp for exp in expenses
        if _is_same_month(exp.get("date"), ref) and exp.get("type", "debit") != "credit"
    ]


def get_monthly_credits(expenses: list[dict[str, Any]], reference_date: date | None = None) -> float:
    """Return sum of current-month credit transactions."""
    ref = _today_or_ref(reference_date)
    return sum(
        float(exp.get("amount") or 0)
        for exp in expenses
        if _is_same_month(exp.get("date"), ref) and exp.get("type") == "credit"
    )


def effective_income(
    base_income: float,
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> float:
    """Single canonical effective income definition: baseIncome + monthlyCredits."""
    return float(base_income or 0) + get_monthly_credits(expenses, reference_date=reference_date)


def normalize_splits(
    needs: int,
    wants: int,
    savings: int,
    active_slider: str = "needs",
) -> dict[str, int]:
    """Auto-balance Needs/Wants/Savings sliders so total always equals 100%."""
    n = max(0, min(100, int(needs)))
    w = max(0, min(100, int(wants)))
    s = max(0, min(100, int(savings)))

    if active_slider == "needs":
        remaining = 100 - n
        other_sum = w + s
        if other_sum == 0:
            w = js_round(remaining / 2)
            s = remaining - w
        else:
            w = js_round(remaining * (w / other_sum))
            s = remaining - w
    elif active_slider == "wants":
        remaining = 100 - w
        other_sum = n + s
        if other_sum == 0:
            n = js_round(remaining / 2)
            s = remaining - n
        else:
            n = js_round(remaining * (n / other_sum))
            s = remaining - n
    else:
        remaining = 100 - s
        other_sum = n + w
        if other_sum == 0:
            n = js_round(remaining / 2)
            w = remaining - n
        else:
            n = js_round(remaining * (n / other_sum))
            w = remaining - n

    n = max(0, n)
    w = max(0, w)
    s = max(0, s)

    total = n + w + s
    if total != 100:
        diff = 100 - total
        if active_slider == "needs":
            if w + diff >= 0:
                w += diff
            else:
                s += diff
        elif active_slider == "wants":
            if n + diff >= 0:
                n += diff
            else:
                s += diff
        else:
            if n + diff >= 0:
                n += diff
            else:
                w += diff

    return {"needs": n, "wants": w, "savings": s}


def compute_monthly_spent(
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, float]:
    """Sum current-month non-credit expenses by bucket."""
    spent: dict[str, float] = {"Needs": 0.0, "Wants": 0.0, "Savings": 0.0}
    for exp in get_current_month_expenses(expenses, reference_date=reference_date):
        bucket = exp.get("bucket")
        if bucket in spent:
            spent[bucket] += float(exp.get("amount") or 0)
    return spent


def compute_monthly_spent_by_category(
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, float]:
    """Sum current-month non-credit expenses by subcategory."""
    spent: dict[str, float] = {}
    for exp in get_current_month_expenses(expenses, reference_date=reference_date):
        cat = exp.get("category") or "Uncategorized"
        spent[cat] = spent.get(cat, 0.0) + float(exp.get("amount") or 0)
    return spent


def compute_dashboard_summary(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute dashboard totals, per-bucket progress, and daily allowances."""
    ref = _today_or_ref(reference_date)
    base_income = float(profile.get("income") or 0)
    credits = get_monthly_credits(expenses, reference_date=ref)
    income = base_income + credits
    splits = profile.get("budgetSplits") or {"needs": 50, "wants": 30, "savings": 20}

    spent = compute_monthly_spent(expenses, reference_date=ref)
    total_spent = spent["Needs"] + spent["Wants"]
    total_saved = spent["Savings"]
    remaining = income - (total_spent + total_saved)

    days_in_month = calendar.monthrange(ref.year, ref.month)[1]
    remaining_days = max(1, days_in_month - ref.day + 1)

    buckets_out: dict[str, dict[str, Any]] = {}
    for bucket in ("Needs", "Wants", "Savings"):
        split_pct = int(splits.get(bucket.lower(), 0))
        limit_amt = income * (split_pct / 100.0)
        b_spent = spent[bucket]
        b_remaining = limit_amt - b_spent
        pct_used = min(100.0, (b_spent / limit_amt) * 100.0) if limit_amt > 0 else 0.0
        actual_split_pct = js_round((b_spent / income) * 100.0) if income > 0 else 0
        daily_allowance = js_round(b_remaining / remaining_days) if (bucket != "Savings" and b_remaining > 0) else 0

        buckets_out[bucket] = {
            "splitPercent": split_pct,
            "targetLimit": round(limit_amt, 2),
            "spent": round(b_spent, 2),
            "remaining": round(b_remaining, 2),
            "percentUsed": round(pct_used, 2),
            "actualSplitPct": actual_split_pct,
            "dailyAllowance": daily_allowance,
            "remainingDays": remaining_days,
        }

    return {
        "effectiveIncome": round(income, 2),
        "baseIncome": round(base_income, 2),
        "monthlyCredits": round(credits, 2),
        "totalSpent": round(total_spent, 2),
        "totalSaved": round(total_saved, 2),
        "remaining": round(remaining, 2),
        "savedPercent": js_round((total_saved / income) * 100.0) if income > 0 else 0,
        "spentPercent": js_round((total_spent / income) * 100.0) if income > 0 else 0,
        "buckets": buckets_out,
    }


def compute_goal_progress(
    goal: dict[str, Any],
    effective_inc: float,
    savings_split: int,
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute accumulated amount, monthly rate, completion %, and ETA for a goal."""
    ref = _today_or_ref(reference_date)
    goal_name = str(goal.get("name") or "")
    target = float(goal.get("target") or 0)
    linked_pct = int(goal.get("linkedSplitPercent") or 0)

    injections = sum(
        float(exp.get("amount") or 0)
        for exp in expenses
        if exp.get("bucket") == "Savings"
        and exp.get("note")
        and f"Goal Injection: {goal_name}" in str(exp.get("note"))
    )

    created_d = _parse_date(goal.get("createdAt")) or ref
    diff_months = (ref.year - created_d.year) * 12 + (ref.month - created_d.month)
    active_months = max(1, diff_months + 1)

    monthly_rate = (effective_inc * (savings_split / 100.0)) * (linked_pct / 100.0)
    accumulated = min(target, float(js_round(injections + (monthly_rate * active_months))))
    pct_complete = min(100.0, (accumulated / target) * 100.0) if target > 0 else 0.0
    remaining = max(0.0, target - accumulated)

    estimated_months: int | None = None
    if remaining <= 0:
        estimated_months = 0
    elif monthly_rate > 0:
        estimated_months = int(math.ceil(remaining / monthly_rate))

    return {
        "id": goal.get("id"),
        "name": goal_name,
        "target": target,
        "linkedSplitPercent": linked_pct,
        "createdAt": goal.get("createdAt"),
        "activeMonths": active_months,
        "monthlyRate": round(monthly_rate, 2),
        "accumulated": accumulated,
        "percentComplete": js_round(pct_complete),
        "estimatedMonths": estimated_months,
    }


def compute_investment_summary(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Aggregate investment holdings and compute 12% CAGR 5-year projection using effective income."""
    ref = _today_or_ref(reference_date)
    income = effective_income(float(profile.get("income") or 0), expenses, reference_date=ref)

    holdings_map: dict[tuple[str, str], dict[str, Any]] = {}
    monthly_rate = 0.0
    allocation_by_type: dict[str, float] = {t: 0.0 for t in INVESTMENT_ASSET_TYPES}

    for exp in expenses:
        if exp.get("bucket") == "Savings" and exp.get("isInvestment"):
            asset_type = str(exp.get("assetType") or "Others")
            if asset_type not in allocation_by_type:
                asset_type = "Others"
            name = str(exp.get("note") or "").strip() or asset_type
            amt = float(exp.get("amount") or 0)
            date_str = str(exp.get("date") or "")

            key = (asset_type, name)
            if key not in holdings_map:
                holdings_map[key] = {
                    "name": name,
                    "type": asset_type,
                    "amount": 0.0,
                    "lastDate": date_str,
                }
            holdings_map[key]["amount"] += amt
            if date_str > holdings_map[key]["lastDate"]:
                holdings_map[key]["lastDate"] = date_str

            allocation_by_type[asset_type] += amt
            if _is_same_month(date_str, ref):
                monthly_rate += amt

    holdings = sorted(holdings_map.values(), key=lambda h: h["amount"], reverse=True)
    total_portfolio = sum(h["amount"] for h in holdings)
    invested_percent = js_round((monthly_rate / income) * 100.0) if income > 0 else 0

    r = 0.12 / 12.0
    n5 = 60
    lump_sum_5 = total_portfolio * ((1.0 + r) ** n5)
    sip_5 = monthly_rate * (((1.0 + r) ** n5 - 1.0) / r) * (1.0 + r) if monthly_rate > 0 else 0.0
    projected_5yr = js_round(lump_sum_5 + sip_5)
    principal_5yr = total_portfolio + (monthly_rate * n5)

    return {
        "totalPortfolio": round(total_portfolio, 2),
        "monthlyRate": round(monthly_rate, 2),
        "investedPercent": invested_percent,
        "projected5Yr": projected_5yr,
        "principal5Yr": round(principal_5yr, 2),
        "holdings": holdings,
        "allocationByType": {k: v for k, v in allocation_by_type.items() if v > 0},
    }


def compute_monthly_audit(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute Monthly Wealth Audit compliance score, status, and bucket variance rows."""
    ref = _today_or_ref(reference_date)
    income = effective_income(float(profile.get("income") or 0), expenses, reference_date=ref)
    splits = profile.get("budgetSplits") or {"needs": 50, "wants": 30, "savings": 20}
    spent = compute_monthly_spent(expenses, reference_date=ref)

    score = 100
    rows: list[dict[str, Any]] = []

    for bucket in ("Needs", "Wants", "Savings"):
        target_split = int(splits.get(bucket.lower(), 0))
        target_amt = income * (target_split / 100.0)
        actual_amt = spent[bucket]
        actual_pct = js_round((actual_amt / income) * 100.0) if income > 0 else 0
        variance = actual_amt - target_amt

        if variance > 0 and target_amt > 0:
            score -= js_round((variance / target_amt) * 30.0)
            status_text = "over"
        elif variance < 0 and bucket == "Savings" and target_amt > 0:
            score -= js_round((abs(variance) / target_amt) * 20.0)
            status_text = "short"
        elif variance < 0:
            status_text = "saved"
        else:
            status_text = "on_target"

        rows.append({
            "bucket": bucket,
            "targetSplit": target_split,
            "targetBudget": round(target_amt, 2),
            "actualSpent": round(actual_amt, 2),
            "actualSplitPct": actual_pct,
            "variance": round(variance, 2),
            "varianceType": status_text,
        })

    score = max(0, min(100, score))
    if score >= 90:
        status = "COMPLIANT"
        rec_msg = "Financial allocations strictly align with the 50/30/20 guidelines. Savings rate targets are fully met."
    elif score >= 70:
        status = "WARNING"
        rec_msg = "Minor slippage in lifestyle allocations. Prune subscription drains to balance savings."
    else:
        status = "NON-COMPLIANT"
        rec_msg = "Severe budget overruns in operating accounts. Review fixed costs and lower discretionary spend."

    return {
        "auditPeriod": ref.strftime("%B %Y"),
        "effectiveIncome": round(income, 2),
        "totalSpent": round(spent["Needs"] + spent["Wants"], 2),
        "totalSaved": round(spent["Savings"], 2),
        "score": score,
        "status": status,
        "recommendation": rec_msg,
        "rows": rows,
    }


def compute_food_delivery_stats(
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute monthly Food Delivery order count, total, and average meal cost."""
    orders = [
        exp for exp in get_current_month_expenses(expenses, reference_date=reference_date)
        if exp.get("category") == "Food Delivery"
    ]
    total = sum(float(x.get("amount") or 0) for x in orders)
    count = len(orders)
    avg = js_round(total / count) if count > 0 else 0
    return {"total": round(total, 2), "count": count, "avg": avg}


def compute_mom_history(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute 3-month stacked bucket history matching getMoMHistory()."""
    ref = _today_or_ref(reference_date)
    months: list[tuple[int, int, str]] = []
    for offset in (2, 1, 0):
        m = ref.month - offset
        y = ref.year
        while m <= 0:
            m += 12
            y -= 1
        months.append((y, m, date(y, m, 1).strftime("%b")))

    needs = [0.0, 0.0, 0.0]
    wants = [0.0, 0.0, 0.0]
    savings = [0.0, 0.0, 0.0]

    for exp in expenses:
        parsed = _parse_date(exp.get("date"))
        if parsed is None:
            continue
        amt = float(exp.get("amount") or 0)
        for idx, (y, m, _lbl) in enumerate(months):
            if parsed.year == y and parsed.month == m:
                b = exp.get("bucket")
                if b == "Needs":
                    needs[idx] += amt
                elif b == "Wants":
                    wants[idx] += amt
                elif b == "Savings":
                    savings[idx] += amt

    if needs[0] == 0 and needs[1] == 0 and profile:
        inc = effective_income(float(profile.get("income") or 0), expenses, reference_date=ref)
        needs[0] = float(js_round(inc * 0.45))
        wants[0] = float(js_round(inc * 0.32))
        savings[0] = float(js_round(inc * 0.23))
        needs[1] = float(js_round(inc * 0.48))
        wants[1] = float(js_round(inc * 0.28))
        savings[1] = float(js_round(inc * 0.24))

    return {
        "labels": [m[2] for m in months],
        "needs": needs,
        "wants": wants,
        "savings": savings,
    }


def evaluate_budget_alerts(
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> list[dict[str, Any]]:
    """Evaluate active Needs/Wants capacity alert banners matching updateAlertsBanner()."""
    ref = _today_or_ref(reference_date)
    income = effective_income(float(profile.get("income") or 0), expenses, reference_date=ref)
    splits = profile.get("budgetSplits") or {"needs": 50, "wants": 30, "savings": 20}
    spent = compute_monthly_spent(expenses, reference_date=ref)
    is_mid_month = ref.day <= 15

    alerts: list[dict[str, Any]] = []
    uncat_count = sum(
        1 for x in expenses
        if x.get("bucket") == "Uncategorized" or x.get("category") == "Uncategorized"
    )
    if uncat_count > 0:
        alerts.append({
            "kind": "uncategorized",
            "severity": "warning",
            "count": uncat_count,
            "message": f"You have {uncat_count} transaction(s) requiring allocation.",
        })

    for bucket in ("Needs", "Wants"):
        limit_amt = income * (int(splits.get(bucket.lower(), 0)) / 100.0)
        if limit_amt <= 0:
            continue
        pct = (spent[bucket] / limit_amt) * 100.0
        severity = None
        threshold = None
        if pct >= 100:
            severity = "danger"
            threshold = 100
        elif pct >= 95:
            severity = "danger"
            threshold = 95
        elif pct >= 90:
            severity = "danger"
            threshold = 90
        elif pct >= 80:
            severity = "warning"
            threshold = 80
        elif pct >= 70:
            severity = "warning"
            threshold = 70
        elif pct >= 50:
            severity = "warning"
            threshold = 50
        elif pct >= 30:
            severity = "info"
            threshold = 30

        if threshold is not None:
            alerts.append({
                "kind": "budget_threshold",
                "bucket": bucket,
                "threshold": threshold,
                "severity": severity,
                "isMidMonth": is_mid_month,
                "percentUsed": round(pct, 2),
            })

    return alerts
