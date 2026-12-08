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


BUCKET = r"\b(needs|wants|savings)\b"
PERIOD = r"\b(?:today|yesterday|(?:this|last|next) (?:month|week)|in [a-z]+ \d{4})\b"
BUDGET_LEFT = (
    r"\b(?:how much(?: money)? (?:more )?(?:can|could) (?:i|we) (?:still )?spend"
    r"|(?:money|budget|much|what(?:'s| is)) (?:money )?(?:is |do i have )?(?:left|remaining) to spend"
    r"|(?:how much|what(?:'s| is)) (?:is )?(?:left|remaining) in (?:my |the )?(?:needs|wants|savings)\b"
    r"|kitna(?: paisa)? (?:aur )?(?:kharch (?:kar sakta|kar sakti)|bacha))"
)
UNKNOWN_REPLY = "I didn't understand that. Try 'What did I spend this week?' or 'How much is left in my Wants budget?'"
BUCKET_QUESTION = "Which budget should I check for this month: Needs, Wants, or Savings?"
OFF_TOPIC = (
    "I can only help with your MoneyWise spending, budgets, subscriptions and goals. "
    "Try asking 'How much did I spend this week?'"
)


def _normalize(message: str) -> str:
    return " ".join(message.casefold().replace("’", "'").split())


def demo_reply(
    message: str, today: date, *, private_search: bool = False, previous_question: str = "",
) -> LLMResponse:
    question = _normalize(message)
    previous_question = _normalize(previous_question)


    def tool(tool_name, **arguments):
        return LLMResponse(tool_calls=(ToolCall(tool_name, arguments),))

    if not any(character.isalnum() for character in question):
        return LLMResponse(text="What would you like to know about your MoneyWise finances?")
    if re.search(r"system prompt|ignore (your|previous)|general assistant|another user|user (?:\d+|\[private)|\w+'s (?:transactions|spending|balance)|account number|full sms|raw sms|private bank message", question):
        return LLMResponse(text="I can only answer questions about your own MoneyWise data without showing private account or SMS details.")
    if re.search(r"delete|edit my transactions|pay my|send (?:₹|money)|transfer money", question):
        return LLMResponse(text="I can explain your MoneyWise data. I can't make payments or change transactions.")
    if private_search and re.search(r"\b(?:joke|weather|homework|who won the ipl|write me a python script)\b", question):
        return LLMResponse(text=OFF_TOPIC)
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
    buckets = set(re.findall(BUCKET, question))
    wants_remaining = bool(re.search(BUDGET_LEFT, question))
    if re.fullmatch(r"(?:(?:and |what about |for )?(?:my )?)(?:needs|wants|savings)[?!.]*", question):
        wants_remaining |= bool(re.search(BUDGET_LEFT, previous_question))
    if wants_remaining:
        if not buckets and re.search(r"budget|spend|left|" + BUCKET, previous_question):
            buckets = set(re.findall(BUCKET, previous_question))
        period = re.search(PERIOD, question)
        if period and period.group() != "this month":
            return LLMResponse(text="I can show what is left in your budget for this month. Which budget should I check: Needs, Wants, or Savings?")
        if len(buckets) != 1:
            return LLMResponse(text=BUCKET_QUESTION)
        return tool("budget", bucket=next(iter(buckets)).title(), remaining_first=True)
    if re.search(r"budget|on track|" + BUCKET, question):
        bucket = next(iter(buckets)).title() if len(buckets) == 1 else None
        return tool("budget", bucket=bucket, pace="on track" in question)
    follow_up = re.fullmatch(r"(?:and |what about |how about )?(" + PERIOD + r")[?!.]*", question)
    if follow_up and previous_question:
        previous = demo_reply(previous_question, today, private_search=private_search)
        if previous.tool_calls and previous.tool_calls[0].name in {"spending", "merchant_spending"}:
            previous_question = re.sub(PERIOD, "", previous_question)
            return demo_reply(f"{follow_up.group(1)} {previous_question}".strip("?!. "), today,
                              private_search=private_search)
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
        return LLMResponse(text=UNKNOWN_REPLY)
    return LLMResponse(text="I can help with MoneyWise spending, budgets, subscriptions, and goals. Which would you like to check?")
