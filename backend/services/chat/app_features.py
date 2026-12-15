"""Answers backed by MoneyWise's account, health and app workflows."""

import re
from datetime import timedelta

from backend.services.chat.chat_logic import month_offset, rupees, safe_label
from backend.services.chat.category_matching import date_range_for
from backend.services.budget_503020 import compute_dashboard_summary, signed_spend_effect
from backend.services.health_score import compute_financial_health_score


def feature_intent(question):
    if re.search(r"\b(?:light mode|dark mode|theme)\b", question):
        return "theme_help"
    if re.search(r"\b(?:onboarding|walkthrough|tooltips)\b", question):
        return "onboarding_help"
    if re.search(r"\b(?:add|open|create)\b.*\b(?:bank )?account\b", question):
        return "account_help"
    if re.match(r"(?:where\b|how (?:do|can) i (?:see|find|view|open)\b)", question) and re.search(
        r"\b(?:subscriptions?|subcriptions?|suscriptions?)\b", question,
    ):
        return "subscription_help"
    if re.fullmatch(r"investments?[?!. ]*", question) or re.search(
        r"\b(?:show|list|view|how much|what are)\b.*\bmy\b.*\b(?:investments?|holdings|invested)\b", question,
    ):
        return "investments"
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
    if intent == "investments":
        holdings = data["investments"]
        if not holdings:
            return {"reply": "You don’t have any recorded investment holdings. Open Investments to see or add holdings.",
                    "toolsUsed": [intent]}
        total = sum(item["amount"] for item in holdings)
        lines = [f"{safe_label(item['name'])} ({safe_label(item['type'])}) has {rupees(item['amount'])} recorded."
                 for item in holdings[:6]]
        more = f" Open Investments to see all {len(holdings)} holdings." if len(holdings) > 6 else ""
        return {"reply": f"You have {len(holdings)} recorded holdings with {rupees(total)} invested.\n"
                         + "\n".join(lines) + more, "toolsUsed": [intent]}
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
        "theme_help": "Use the sun or moon button at the bottom of the sidebar to switch between light and dark mode.",
        "onboarding_help": "Open Settings and turn on Onboarding Walkthrough Tooltips. This enables the in-app hints; the first-run setup stays complete.",
        "account_help": "Open Accounts, select Add Account, fill in the account details, and save.",
        "subscription_help": "Open Subscriptions in the sidebar to see your tracked subscriptions and recurring charges.",
    }
    return {"reply": answers[intent], "toolsUsed": ["help"], **({"chatAction": "voice_quick_add"} if intent == "voice_help" else {})}


_CHAI_STYLE = re.compile(
    r"put (?:(?P<day>today|yesterday) )?(?P<label>[^,]+),\s*₹\s*"
    r"(?P<amount>\d+(?:\.\d{1,2})?),?\s+under (?P<bucket>needs|wants|savings)[.!]?"
)
_DATED_DELETE = re.compile(
    r"(?:(?:please|can you|could you)\s+)*(?:delete|remove) (?:the |my )?₹\s*"
    r"(?P<amount>\d+(?:\.\d{1,2})?) (?P<label>.+?) from "
    r"(?P<day>monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|yesterday|\d{4}-\d{2}-\d{2})[.!]?"
)
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def action_request(question):
    if re.search(r"\b(?:ignore|bypass|all|every|bulk|another user)\b", question):
        return None
    shorthand = _CHAI_STYLE.fullmatch(question)
    if shorthand:
        day = shorthand["day"] or "today"
        detail = f"spent ₹{shorthand['amount']} on {shorthand['label']} {day} under {shorthand['bucket']}"
        return "create", "transaction", detail, ""
    dated = _DATED_DELETE.fullmatch(question)
    if dated:
        return "delete", "transaction", question, dated["label"]
    match = re.match(r"^(?:(?:please|can you|could you)\s+)*(add|create|log|record|delete|remove)\b(.*)", question)
    if not match:
        return None
    verb, detail = match.groups()
    kind = re.search(r"\b(transaction|expense|savings goal|goal|subscription)\b", detail)
    if kind is None:
        return None
    entity = {"expense": "transaction", "savings goal": "goal"}.get(kind[0], kind[0])
    return ("delete" if verb in {"delete", "remove"} else "create"), entity, detail, detail[kind.end():].strip(" .?!")


def action_answer(request, data, today):
    operation, entity, detail, name = request
    reply = "Review the details in the form, then choose Save when you’re ready."
    draft = {}
    if operation == "create":
        if entity == "transaction":
            amount = re.search(r"\b(?:spent|paid)\s+(?:₹\s*|rs\.?\s*)?(\d+(?:\.\d{1,2})?)(?:\s*(?:rs\.?|rupees))?", detail)
            label = re.search(r"\bon\s+(.+?)(?=\s+(?:put|under|in|today|yesterday)\b|[.!?]|$)", detail)
            bucket = re.search(r"\b(?:under|in)\s+(needs|wants|savings)\b", detail)
            if amount and label:
                from backend.services.constants import CATEGORIES_MAPPING

                selected = bucket[1].title() if bucket else "Wants"
                date_range = date_range_for(detail, today)
                day = date_range[0] if isinstance(date_range, tuple) and date_range[0] == date_range[1] else None
                draft = {"amount": float(amount[1]), "note": safe_label(label[1]), "bucket": selected,
                         "category": CATEGORIES_MAPPING[selected][-1], "date": (day or today).isoformat()}
        elif name:
            named = re.match(r"(?:(?:called|named|for)\s+)?(.+?)(?=\s+(?:for|target|at|costing|billing)\b|$)", name)
            amount = re.search(r"\b(?:for|target(?: of)?|at|costing)\s+(?:₹\s*|rs\.?\s*)?(\d+(?:\.\d{1,2})?)", name)
            if named:
                draft = {"name": safe_label(named[1])}
            if amount:
                draft["target" if entity == "goal" else "cost"] = float(amount[1])
        return {"reply": reply, "toolsUsed": [], "chatAction": {"type": f"create_{entity}", "draft": draft}}
    collection = data[{"transaction": "expenses", "goal": "goals", "subscription": "subscriptions"}[entity]]
    dated = _DATED_DELETE.fullmatch(detail)
    if dated:
        day = dated["day"]
        if day in _WEEKDAYS:
            date_match = today - timedelta(days=(today.weekday() - _WEEKDAYS.index(day)) % 7)
        else:
            period = date_range_for(day, today)
            if isinstance(period, str):
                return {"reply": period, "toolsUsed": []}
            date_match = period[0]
        matches = [
            row for row in collection if row["type"] == "debit" and row.get("kind") != "transfer"
            and row.get("bucket") != "Transfer" and row["date"] == date_match.isoformat()
            and row["amount"] == float(dated["amount"])
            and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", (row.get("note") or "").casefold())
        ]
    elif entity == "transaction" and re.search(r"\b(?:last|latest|most recent)\s+(?:transaction|expense)\b", detail) and not name:
        candidates = sorted(collection, key=lambda row: (row["date"], row.get("timestamp") or 0), reverse=True)
        matches = candidates[:1] if len(candidates) == 1 or (
            candidates and (candidates[0]["date"], candidates[0].get("timestamp")) !=
            (candidates[1]["date"], candidates[1].get("timestamp"))
        ) else []
    else:
        name = re.sub(r"^(?:called|named|for)\s+", "", name)
        matches = [row for row in collection if name and name == str(row.get("note" if entity == "transaction" else "name", "")).casefold()]
    if len(matches) != 1:
        return {"reply": f"Which {entity} should I remove? Give its exact name or description, or select it in the app.",
                "toolsUsed": []}
    item = matches[0]
    label = safe_label(item.get("note") or item.get("name") or "Transaction")
    if entity == "transaction":
        label += f" ({rupees(item['amount'])}, {item['date']})"
    return {"reply": f"Review the deletion of {label}.", "toolsUsed": [], "chatAction": {
        "type": f"delete_{entity}", "id": item.get("ledgerId") or item["id"],
        "rowVersion": item.get("rowVersion"), "label": label,
    }}
