"""Read-only financial calculations and server-owned chat responses."""

import re
from calendar import monthrange
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
from math import ceil

from backend.services.budget_503020 import (
    compute_dashboard_summary, compute_goal_progress, counts_as_spend, effective_income, signed_spend_effect,
)
from backend.services.chat.intents import BUCKET_QUESTION
from backend.services.constants import CATEGORIES_MAPPING
from backend.services.subscriptions import merge_subscriptions

FOOD = {"Groceries", "Food Delivery", "Dining Out"}
assert FOOD <= {category for categories in CATEGORIES_MAPPING.values() for category in categories}


def month_offset(day, offset):
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def rupees(amount):
    whole, fraction = f"{abs(amount):.2f}".split(".")
    lead, tail = whole[:-3], whole[-3:]
    groups = []
    while lead:
        groups.insert(0, lead[-2:])
        lead = lead[:-2]
    value = ",".join([*groups, tail])
    return ("−" if amount < 0 else "") + "₹" + value + (f".{fraction}" if fraction != "00" else "")


def date_range(start, end):
    return f"{start:%d %b %Y} to {end:%d %b %Y}"


def spending(expenses, start, end, categories=()):
    period = [row for row in expenses if start.isoformat() <= row["date"] <= end.isoformat()]
    debits = [row for row in period if counts_as_spend(row)]
    matching = [row for row in period if signed_spend_effect(row) and (not categories or row["category"] in categories)]
    by_category = Counter()
    for row in matching:
        by_category[row["category"]] += signed_spend_effect(row)
    return {
        "has_history": bool(period), "count": sum(counts_as_spend(row) for row in matching),
        "total": round(sum(signed_spend_effect(row) for row in matching), 2),
        "uncategorized": round(sum(row["amount"] for row in debits if row["category"] == "Uncategorized" or row["bucket"] == "Uncategorized"), 2),
        "ranking": by_category.most_common(),
    }


def spending_answer(data, today, args):
    start, end = args.get("start", today.replace(day=1)), args.get("end", today)
    if not isinstance(start, date) or not isinstance(end, date) or start > end or end > today:
        return "Choose a valid range of past or current dates."
    dates = date_range(start, end)
    expenses = data["expenses"]
    category = args.get("category")
    categories = FOOD if args.get("food") is True else (category,) if category else ()
    result = spending(expenses, start, end, categories)
    if not result["has_history"]:
        earliest = min((row["date"] for row in expenses), default=None)
        if earliest:
            return f"No transaction data for {dates}. Your earliest ledger date is {earliest}."
        return f"No transactions yet for {dates}. Android can capture supported bank SMS and notifications when enabled."
    if args.get("compare"):
        prior_start = month_offset(start, -1)
        prior_end = prior_start.replace(day=min(end.day, monthrange(prior_start.year, prior_start.month)[1]))
        previous = spending(expenses, prior_start, prior_end, categories)
        earlier = date_range(prior_start, prior_end)
        if not previous["has_history"]:
            return f"There is no earlier data for {earlier}. Spending for {dates} was {rupees(result['total'])}."
        delta = round(result["total"] - previous["total"], 2)
        change = f"{delta / previous['total']:+.0%}" if previous["total"] else "percentage unavailable because the earlier total was zero"
        return f"{dates}: {rupees(result['total'])}. {earlier}: {rupees(previous['total'])}. Change: {rupees(delta)} ({change})."
    if (args.get("top") or args.get("breakdown")) and result["ranking"]:
        ranking = Counter()
        for category, amount in result["ranking"]:
            ranking["Food" if category in FOOD else category] += amount
        if args.get("breakdown"):
            categories = ", ".join(
                f"{safe_label(label)} {rupees(amount)}"
                for label, amount in ranking.most_common(5)
            )
            remainder = sum(amount for _, amount in ranking.most_common()[5:])
            if remainder:
                categories += f", and {rupees(remainder)} across other categories"
            return f"You spent {rupees(result['total'])} from {dates}. Your biggest categories were {categories}."
        label, amount = ranking.most_common(1)[0]
        return f"Your biggest spending category for {dates} was {safe_label(label)} at {rupees(amount)}."
    note = f" {rupees(result['uncategorized'])} was uncategorized, so category totals may be incomplete." if result["uncategorized"] else ""
    if args.get("recipe"):
        note += " I can help with the spending part of your question."
    if args.get("food_tip") and result["ranking"]:
        label, amount = result["ranking"][0]
        note += f" Start by reviewing {safe_label(label)}, your largest food category at {rupees(amount)}."
    return f"For {dates}, you spent {rupees(result['total'])} across {result['count']} matching transactions.{note}"


def budget_answer(data, today, args, *, trace=None):
    if data["profile"] is None:
        return "You haven't set up a budget. Open Settings → Modify Budget Parameters → Save Split Allocations."
    if args.get("remaining_first") and not args.get("bucket"):
        return BUCKET_QUESTION
    summary = compute_dashboard_summary(data["profile"], data["expenses"], today, accounts=data.get("accounts"))
    elapsed = today.day / monthrange(today.year, today.month)[1]
    if trace is not None:
        trace.append({"label": "Calculated the monthly budget", "detail": (
            f"Effective income is {rupees(summary['baseIncome'])} base income plus "
            f"{rupees(summary['monthlyCredits'])} eligible credits. "
            "Budget spend excludes internal transfers and excluded accounts, and subtracts card refunds."
        )})
    lines = []
    for bucket, values in summary["buckets"].items():
        if args.get("bucket") not in (None, bucket):
            continue
        limit, spent, left = (values[key] for key in ("targetLimit", "spent", "remaining"))
        usage = spent / limit if limit > 0 else None
        pace = "no percentage with a zero limit" if usage is None else f"{usage:.0%} used, " + ("ahead of pace" if usage > elapsed else "on track")
        status = f"{rupees(-left)} over" if left < 0 else f"{rupees(left)} left"
        if trace is not None:
            pace_detail = f"{rupees(spent)} ÷ {rupees(limit)} = {usage:.0%} used." if usage is not None else "No percentage applies to a zero limit."
            trace.append({"label": f"{bucket} calculation", "detail": (
                f"{values['splitPercent']}% of {rupees(summary['effectiveIncome'])} gives a {rupees(limit)} budget. "
                f"{rupees(limit)} − {rupees(spent)} net spend = {rupees(left)} remaining. "
                f"{pace_detail} {today.day} of {monthrange(today.year, today.month)[1]} days elapsed ({elapsed:.0%})."
            )})
        if args.get("remaining_first"):
            return f"{rupees(left) if left >= 0 else rupees(-left)} {'left in' if left >= 0 else 'over'} your {bucket} budget this month ({pace})."
        lines.append(f"{bucket}: {rupees(spent)} spent of {rupees(limit)}, {status} ({pace}).")
    return f"{today:%B %Y}, {elapsed:.0%} of the month elapsed. " + " ".join(lines)


def safe_label(label):
    # Labels are rendered as plain text and never sent to the provider.
    return redact(str(label))[:40]


def subscription_answer(data, today, args):
    expenses = [row for row in data["expenses"] if row["type"] == "debit" and row["date"] <= today.isoformat()]
    subscriptions = merge_subscriptions(data["subscriptions"], expenses, today)
    if not subscriptions:
        return "No subscriptions found."
    lines = []
    for sub in subscriptions:
        used = sub.get("lastUsedDate")
        if args.get("unused") and (sub.get("isFromExpenses") or not used or used > (today - timedelta(days=30)).isoformat()):
            continue
        name = sub["name"]
        candidates = [
            row["date"] for row in expenses
            if (row["isRecurring"] or row["category"] == "OTT Subscriptions" or "subscription" in row["note"].lower())
            and row["note"].removeprefix("Subscription: ").removeprefix("AutoSMS: ").casefold() == name.casefold()
        ]
        charge = f", last charge {max(candidates)}" if candidates else ""
        lines.append(f"{safe_label(name)} {rupees(sub['cost'])}{charge}")
    if args.get("unused"):
        if not lines:
            return "No subscriptions with recorded inactivity of 30 days or more."
        return "These subscriptions haven’t been used in at least 30 days. " + "; ".join(lines[:4]) + "."
    listing = "; ".join(lines[:4])
    if args.get("count"):
        return f"You have {len(subscriptions)} tracked {'subscription' if len(subscriptions) == 1 else 'subscriptions'}, totaling {rupees(sum(sub['cost'] for sub in subscriptions))} a month. {listing}."
    return f"{today:%B %Y}: {rupees(sum(sub['cost'] for sub in subscriptions))} monthly. {listing}."


def goal_answer(data, today, args, *, trace=None, card_data=None):
    goals = data["goals"]
    name = args.get("name", "").strip().casefold()
    question = args.get("goal_question", "")
    named = [goal for goal in goals if goal["name"].strip() and re.search(
        rf"(?<!\w){re.escape(goal['name'].strip().casefold())}(?!\w)", question
    )]
    matched = named or [goal for goal in goals if goal["name"].casefold() == name]
    if not matched and name:
        matched = [goal for goal in goals if name in goal["name"].casefold()]
    if len(matched) != 1:
        if not goals:
            return "You haven't set any savings goals yet."
        if len(goals) != 1 or name:
            if trace is not None:
                trace.append({"label": "Asked which goal to use", "detail": "The question did not identify exactly one saved goal."})
            return "Which savings goal did you mean? " + ", ".join(safe_label(goal["name"]) for goal in goals[:5]) + "?"
        matched = goals
    goal = matched[0]
    created = date.fromisoformat(goal["createdAt"][:10])
    first = max(month_offset(today, -2), created)
    contributions = [
        row for row in data["expenses"]
        if row["type"] == "debit" and row["bucket"] == "Savings" and row["category"] == "Emergency Fund"
        and row["note"] == f"Goal Injection: {goal['name']}" and created.isoformat() <= row["date"] <= today.isoformat()
    ]
    saved = sum(row["amount"] for row in contributions)
    target = goal["target"]
    if trace is not None:
        trace.append({"label": "Matched the savings goal", "detail": f"Selected {safe_label(goal['name'])}, with a target of {rupees(target)}."})
        trace.append({"label": "Counted recorded contributions", "detail": (
            f"{len(contributions)} eligible Savings contributions since the goal was created totaled {rupees(saved)}."
        )})
    recent = sum(row["amount"] for row in contributions if row["date"] >= first.isoformat())
    months = (today.year - first.year) * 12 + today.month - first.month + 1
    progress = f"{safe_label(goal['name'])}: {rupees(saved)} saved of {rupees(target)} ({saved / target:.0%})."
    card_remaining = None
    profile = data.get("profile")
    if profile:
        accounts = data.get("accounts")
        income = effective_income(profile.get("income", 0), data["expenses"], today, accounts)
        card = compute_goal_progress(goal, income, profile.get("budgetSplits", {}).get("savings", 20),
                                     data["expenses"], today)
        card_remaining = max(0, target - card["accumulated"])
        if trace is not None:
            planned = card["monthlyRate"] * card["activeMonths"]
            trace.append({"label": "Checked the goal card", "detail": (
                f"The card includes {rupees(card['monthlyRate'])} per month in planned allocations "
                f"over {card['activeMonths']} months ({rupees(planned)}). "
                f"It shows {rupees(card['accumulated'])} of {rupees(target)}, "
                f"leaving {rupees(max(0, target - card['accumulated']))} on the card."
            )})
        progress = (
            f"Your {safe_label(goal['name'])} goal card shows {rupees(card['accumulated'])} of {rupees(target)} "
            f"({card['percentComplete']}%), with {rupees(max(0, target - card['accumulated']))} left. "
            f"You've recorded {rupees(saved)} in contributions; the card also includes planned allocations."
        )
    if card_data is not None:
        balance = card["accumulated"] if profile else saved
        card_data.update(name=safe_label(goal["name"]), target=target, balance=balance,
                         contributed=saved, remaining=max(0, target - balance))
    deadline_months = args.get("deadline_months")
    if deadline_months is not None:
        if type(deadline_months) is not int or not 1 <= deadline_months <= 120:
            return "Choose a goal deadline between 1 and 120 months."
        remaining = max(0, target - saved)
        period = f"{deadline_months} {'month' if deadline_months == 1 else 'months'}"
        def monthly(amount):
            return (Decimal(str(amount)) / deadline_months).quantize(Decimal("0.01"), rounding=ROUND_CEILING)
        required = monthly(remaining)
        if card_data is not None:
            card_data.update(months=deadline_months, monthly=float(required),
                             cardMonthly=float(monthly(card_data["remaining"])))
        detail = (f"{rupees(target)} target minus {rupees(saved)} recorded leaves {rupees(remaining)}. "
                  f"{rupees(remaining)} ÷ {period} = {rupees(required)} per month, rounded up to the next paisa.")
        answer = (f"To reach {safe_label(goal['name'])} in {period}, put aside {rupees(required)} per month "
                  f"based on your {rupees(saved)} in recorded contributions.")
        if card_remaining is not None and card_remaining != remaining:
            detail += f" Using the goal card's remaining amount, {rupees(card_remaining)} ÷ {period} = {rupees(monthly(card_remaining))} per month."
            answer += f" Using the goal card balance, which includes planned allocations, the monthly amount is {rupees(monthly(card_remaining))}."
        if trace is not None:
            trace.append({"label": "Calculated monthly savings for your deadline", "detail": detail})
        return answer
    if saved >= target:
        return progress + " You've reached your goal."
    if recent <= 0:
        if trace is not None:
            trace.append({"label": "Skipped the completion estimate", "detail": "There were no eligible contributions in the recent period."})
        return progress + " There's no recent contribution history to estimate a finish date yet."
    rate = recent / months
    eta = ceil((target - saved) / rate)
    if eta > (9999 - today.year) * 12 + (12 - today.month):
        return progress + " The estimated completion date is too far away to show."
    if trace is not None:
        trace.append({"label": "Estimated completion from recorded contributions", "detail": (
            f"{rupees(recent)} over {months} months averages {rupees(rate)} per month. "
            f"The remaining recorded amount is {rupees(target - saved)}. "
            f"At that rate, the estimate rounds up to {eta} months."
        )})
    return progress + f" Based on recorded contributions of {rupees(rate)} per month over {date_range(first, today)}, about {eta} months ({month_offset(today, eta):%B %Y})."


def help_answer(data, today, args):
    if args.get("topic") == "pricing":
        return "Plans and pricing aren't final yet."
    return "In-app help for that question is awaiting review."


TOOLS = {
    "spending": spending_answer,
    "budget": budget_answer,
    "subscriptions": subscription_answer,
    "goals": goal_answer,
    "help": help_answer,
}


def redact(text):
    if re.search(r"(?i)\b(?:debited|credited)\b", text) and re.search(r"(?i)\b(?:a/c|acct|avl bal|utr)\b", text):
        return "[private bank message]"
    text = re.sub(r"(?i)(?:account|a/c|acct|balance|avl bal)\s*[:#]?\s*(?:INR|₹|Rs\.?|[x*]+)?\s*[\d,. -]{3,}", "[private detail] ", text)
    text = re.sub(r"(?<!\w)\+?\d(?:[ -]?\d){7,}(?!\w)", "[private number]", text)
    return re.sub(r"[\w.+-]+@[\w.-]+", "[private address]", text)
