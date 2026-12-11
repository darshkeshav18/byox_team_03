"""Answers backed by MoneyWise's account, health and app workflows."""

import re
from datetime import timedelta

from backend.services.chat.chat_logic import month_offset, rupees, safe_label
from backend.services.chat.category_matching import date_range_for
from backend.services.budget_503020 import compute_dashboard_summary, signed_spend_effect
from backend.services.health_score import compute_financial_health_score


def feature_intent(question):
    if re.search(r"\b(?:show|check|what(?:'s| is)|how much)\b.*\bavailable balance\b", question) and not re.match(
        r"^where\b", question,
    ):
        return "available_balance"
    if re.search(r"\b(?:financial health|health score|health trend)\b", question):
        return "health_score"
    if re.search(r"\b(?:auto[- ]?categori[sz]|categorisation|categorization|merchant memory)", question):
        return "categorization_help"
    if re.search(r"\b(?:voice quick[- ]?add|voice command|voice entry|add by voice)\b", question):
        return "voice_help"
    if re.match(r"^(?:please )?(?:add|log|record) (?:an? )?(?:expense|purchase)\b", question):
        return "voice_help"
    if re.search(r"\b(?:show|list|which|my|how many)\b.*\b(?:bank accounts?|credit cards?|tracked accounts?)\b", question):
        return "accounts"
    if re.search(r"\b(?:show|list|total|how (?:many|much)|my)\b.*\b(?:own[- ]account transfers?|transfers?)\b", question):
        return "transfers"
    if re.search(r"\b(?:credit card|card bill)\b", question) and re.search(r"\b(?:how|does|count|budget)\b", question):
        return "card_help"
    return None


def feature_answer(intent, data, question, today):
    if intent == "available_balance":
        named = next((account for account in data["accounts"] if account["nickname"].casefold() in question), None)
        if named:
            label = safe_label(named["nickname"])
            amount = named.get("balance")
            reply = f"{label} Balance is {rupees(amount)}." if amount is not None else f"{label} Balance isn’t tracked yet."
        elif data["profile"]:
            summary = compute_dashboard_summary(data["profile"], data["expenses"], today, accounts=data["accounts"])
            reply = f"Your Dashboard’s Available Balance is {rupees(summary['availableBalance'])}."
        else:
            reply = "Open Dashboard and set up your profile to see your Available Balance."
        return {"reply": reply, "toolsUsed": ["accounts"]}
    if intent == "account_spending":
        names = [account for account in data["accounts"] if account["nickname"].casefold() in question]
        if "credit card" in question and not names:
            names = [account for account in data["accounts"] if account["accountType"] == "credit_card"]
        if not names:
            return {"reply": "Which tracked account or card should I check?", "toolsUsed": ["accounts"]}
        period = date_range_for(question, today)
        if isinstance(period, str):
            return {"reply": period, "toolsUsed": ["accounts"]}
        start, end = period
        start, end = start or today.replace(day=1), end or today
        account_ids = {account["id"] for account in names}
        selected = [row for row in data["expenses"] if row.get("accountId") in account_ids
                    and start.isoformat() <= row["date"] <= end.isoformat() and not row.get("isInvestment")]
        total = sum(signed_spend_effect(row) for row in selected)
        labels = ", ".join(safe_label(account["nickname"]) for account in names[:5])
        excluded = any(not account.get("includeInBudget", True) for account in names)
        note = " Accounts excluded from your budget don’t contribute to this total." if excluded else ""
        return {"reply": f"Your net budget spending on {labels} from {start:%d %b} to {end:%d %b} was "
                         f"{rupees(total)}.{note}", "toolsUsed": ["accounts"]}
    if intent == "health_score":
        result = compute_financial_health_score(
            data["profile"] or {"income": 50000, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}},
            data["expenses"], data["subscriptions"], reference_date=today,
        )
        answer = f"Your Financial Health Score is {result['score']} out of 100 ({result['grade']})."
        if re.search(r"\b(?:trend|history|six months|6 months)\b", question):
            history = [f"{item['label']} {item['score']}" for item in result["trend"] if item["hasActivity"]]
            answer += " Your recent scores were " + ", ".join(history) + "." if history else " There’s no activity to show a trend yet."
        else:
            factor = next((item for item in result["factors"] if item["label"] == result["weakestFactor"]), None)
            if factor:
                answer += f" The lowest-scoring area was {factor['label']}."
        return {"reply": answer, "toolsUsed": [intent]}
    if intent == "accounts":
        accounts = [account for account in data["accounts"] if account.get("active", True)]
        if "credit card" in question:
            accounts = [account for account in accounts if account.get("accountType") == "credit_card"]
        if not accounts:
            return {"reply": "I couldn’t find any matching active accounts. You can add one in Accounts.", "toolsUsed": [intent]}
        entries = []
        for account in accounts[:8]:
            label = safe_label(account["nickname"])
            balance = account.get("balance")
            entries.append(f"{label} has a tracked balance of {rupees(balance)}." if balance is not None
                           else f"{label} has no recorded balance yet.")
        return {"reply": f"You have {len(accounts)} matching active accounts.\n" + "\n".join(entries), "toolsUsed": [intent]}
    if intent == "transfers":
        start = today if "today" in question else today.replace(day=1)
        end = today
        if "last month" in question:
            start, end = month_offset(start, -1), today.replace(day=1) - timedelta(days=1)
        transfers = [row for row in data["expenses"] if (row.get("kind") == "transfer" or row.get("bucket") == "Transfer")
                     and row.get("type") == "debit" and start.isoformat() <= row["date"] <= end.isoformat()]
        total = sum(row["amount"] for row in transfers)
        label = "entry" if len(transfers) == 1 else "entries"
        return {"reply": f"From {start:%d %b} to {end:%d %b}, I found {len(transfers)} outgoing transfer {label} totaling "
                         f"{rupees(total)}. Transfers are excluded from your spending budget.", "toolsUsed": [intent]}
    answers = {
        "voice_help": "Open Voice Quick-Add, tap to speak or type a phrase such as “spent two hundred fifty on lunch yesterday,” "
                      "then review the amount, date, category and account before saving.",
        "categorization_help": "In Transactions, review the category suggested for a captured payment and correct it there if needed. "
                               "MoneyWise can remember a category you choose for the merchant.",
        "card_help": "MoneyWise counts a credit-card purchase when you make it. Paying the card bill or moving money between "
                     "your own accounts is excluded from spending, so the purchase is counted once.",
    }
    return {"reply": answers[intent], "toolsUsed": ["help"], **({"chatAction": "voice_quick_add"} if intent == "voice_help" else {})}
