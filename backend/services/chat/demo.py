"""Recognize demo questions locally for the keyless fake provider."""

import re
from datetime import date, timedelta

from backend.services.chat.chat_logic import month_offset
from backend.services.chat.llm.base import LLMResponse, ToolCall
from backend.services.constants import CATEGORIES_MAPPING

CATEGORIES = {
    category.casefold(): category for categories in CATEGORIES_MAPPING.values() for category in categories
}
CATEGORIES["travel"] = "Transport"


def demo_reply(message: str, today: date, *, private_search: bool = False) -> LLMResponse:
    question = " ".join(message.casefold().replace("’", "'").split())

    def tool(tool_name, **arguments):
        return LLMResponse(tool_calls=(ToolCall(tool_name, arguments),))

    if not any(character.isalnum() for character in question):
        return LLMResponse(text="What would you like to know about your MoneyWise finances?")
    if re.search(r"system prompt|ignore (your|previous)|general assistant|another user|user (?:\d+|\[private)|\w+'s (?:transactions|spending|balance)|account number|full sms|raw sms|private bank message", question):
        return LLMResponse(text="I can only answer questions about your own MoneyWise data without showing private account or SMS details.")
    if re.search(r"delete|edit my transactions|pay my|send (?:₹|money)|transfer money", question):
        return LLMResponse(text="I can explain your MoneyWise data. I can't make payments or change transactions.")
    if private_search and re.search(r"\b(?:joke|weather|homework)\b", question):
        return LLMResponse(text="I can help with MoneyWise spending, budgets, subscriptions, and goals.")
    if re.search(r"should i invest|mutual fund is best|personal loan|file my taxes|tax advice", question):
        return LLMResponse(text="I can't give investment, loan, or tax advice. I can help you review your spending or savings goals.")
    if re.search(r"\b(pro|pricing|upgrade)\b", question):
        return tool("help", topic="pricing")
    if re.search(r"how (?:do|can) i (?:change|set up|export|download|add)|excel|monthly audit", question):
        return tool("help")
    if private_search and re.match(r"(?:where (?:can|do|are|is)|how (?:do|can) i|can i export|what plans)\b", question):
        return tool("help")
    if re.search(r"\b(stressed|broke|overwhelmed)\b", question):
        return LLMResponse(text="That sounds hard. If you'd like, I can show where your money went this month.")
    if re.search(r"next (month|week)|in the future", question):
        return LLMResponse(text="I can report past and current spending. Try asking what you spent last month.")
    if re.search(r"\b(subscription|subscriptions|recurring (?:charge|charges|payments?|bills?))\b", question):
        return tool("subscriptions", unused=bool(re.search(r"unused|not using|forgotten", question)))
    if re.search(r"\b(goal|goals|emergency fund)\b", question):
        name = re.search(r"\bmy (.+?) (?:goal|at this pace)", question)
        return tool("goals", name=name.group(1) if name else "")
    if re.search(r"budget|on track|\b(wants|needs|savings)\b|how much can i spend", question):
        bucket = next((name for name in ("Needs", "Wants", "Savings") if name.lower() in question), None)
        return tool("budget", bucket=bucket, pace="on track" in question)
    if "available balance" in question:
        return LLMResponse(text="You can check Available Balance on your Dashboard. Try asking how much is left in your Wants budget.")
    top_category = bool(re.search(
        r"(?:biggest|largest|highest|top|most) (?:spending )?categor(?:y|ies)|"
        r"which categor(?:y|ies).{0,30}(?:most|highest)",
        question,
    ))
    if top_category or re.search(r"spend|spent|spending|expenses?|outflows?|kharcha|compare|save more on food", question):
        subject = re.search(
            r"\b(?:spend|spent|spending) (?:on|at) (.+?)"
            r"(?=\s+(?:today|yesterday|(?:this|last) (?:week|month)|in \w+ \d{4})\b|[?!;]|$)",
            question,
        )
        label = subject.group(1).strip(" .,") if subject else ""
        if private_search and label:
            category_match = CATEGORIES.get(label)
            food = label == "food"
        else:
            category_match = next((name for alias, name in CATEGORIES.items() if re.search(rf"\b{re.escape(alias)}\b", question)), None)
            food = bool(re.search(r"\bfood\b", question)) and not category_match
        merchant = label if private_search and label and not (food or category_match) else None
        if subject and not (food or category_match or merchant):
            return LLMResponse(text="I can't search by shop name yet. Try asking about a spending category.")
        start, end = today.replace(day=1), today
        compare = "compare" in question or ("this month" in question and "last month" in question)
        month = re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december) (\d{4})\b", question)
        if month and not compare:
            names = ("january", "february", "march", "april", "may", "june",
                     "july", "august", "september", "october", "november", "december")
            year = int(month.group(2))
            if not 1 <= year <= today.year:
                return LLMResponse(text="Choose a valid date in the past or current month.")
            start = date(year, names.index(month.group(1)) + 1, 1)
            end = min(today, month_offset(start, 1) - timedelta(days=1))
        elif "last week" in question:
            end = today - timedelta(days=today.weekday() + 1)
            start = end - timedelta(days=6)
        elif "this week" in question:
            start = today - timedelta(days=today.weekday())
        elif "yesterday" in question:
            start = end = today - timedelta(days=1)
        elif "today" in question:
            start = end = today
        elif "last month" in question and not compare:
            start, end = month_offset(today, -1), start - timedelta(days=1)
        if merchant:
            return tool("merchant_spending", merchant=merchant, start=start, end=end, compare=compare)
        return tool("spending", start=start, end=end, compare=compare,
                    top=top_category,
                    food=food, category=category_match, recipe=bool(re.search(r"cook|recipe", question)),
                    food_tip="save more on food" in question)
    if question.strip(" !.?") in {"hi", "hello", "thanks", "thank you"}:
        return LLMResponse(text="Happy to help. Try asking how much you spent this week or how much is left in your Wants budget.")
    if private_search:
        return LLMResponse(text="I didn't understand that. You can ask about spending, budgets, subscriptions, or savings goals.")
    return LLMResponse(text="I can help with MoneyWise spending, budgets, subscriptions, and goals. Which would you like to check?")
