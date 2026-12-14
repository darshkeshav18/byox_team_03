"""Recognize demo questions locally for the keyless fake provider."""

import re
from datetime import date, timedelta

from backend.services.chat.chat_logic import month_offset
from backend.services.chat.intents import (
    BUCKET_QUESTION, PERIOD, BudgetIntent, budget_intent, normalize_question, spending_followup,
)
from backend.services.chat.llm.base import LLMResponse, ToolCall
from backend.services.constants import CATEGORIES_MAPPING

CATEGORIES = {
    category.casefold(): category for categories in CATEGORIES_MAPPING.values() for category in categories
}
CATEGORIES["travel"] = "Transport"


UNKNOWN_REPLY = "I didn't understand that. Try 'What did I spend this week?' or 'How much is left in my Wants budget?'"
OFF_TOPIC = (
    "I can only help with your MoneyWise spending, budgets, subscriptions and goals. "
    "Try asking 'How much did I spend this week?'"
)


def demo_reply(
    message: str, today: date, *, private_search: bool = False, history: tuple[str, ...] = (),
) -> LLMResponse:
    question = normalize_question(message)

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
    if re.search(r"\b(?:subscriptions?|recurring (?:charge|charges|payments?|bills?)|"
                 r"(?:bills?|charges) (?:am i|do i) .{0,45}every month)\b", question):
        unused = bool(re.search(r"unused|not using|forgotten|haven't used|never use|no longer use", question))
        return tool("subscriptions", unused=unused, count=bool(re.search(r"\bhow many\b", question)))
    goal_pattern = r"\b(goal|goals|emergency fund)\b"
    deadline_pattern = r"\b(?:in|within|over)\s+(\d{1,3}|one|two|three|four|five|six)\s+months?\b"
    previous_goal = normalize_question(history[-1]) if history else ""
    deadline = re.search(deadline_pattern, question)
    selection = bool(re.fullmatch(r"[\w -]{1,70}[?!.]*", question) and len(question.split()) <= 8)
    prior_deadline = re.search(deadline_pattern, previous_goal) if re.search(goal_pattern, previous_goal) else None
    if re.search(goal_pattern, question) or (
        re.search(goal_pattern, previous_goal) and (deadline or (selection and prior_deadline))
    ):
        name = re.search(r"\b(?:savings )?goal (?:for|named|called) (.+?)[?!.]*$", question)
        name = name or re.search(r"\bmy (.+?) (?:goal|at this pace)", question)
        requested = deadline or (prior_deadline if selection else None)
        args = {"name": name.group(1) if name else ("Emergency Fund" if "emergency fund" in question else ""),
                "goal_question": question}
        if requested:
            number = requested[1]
            words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
            args["deadline_months"] = int(number) if number.isdigit() else words[number]
            if deadline and not re.search(goal_pattern, question):
                args["goal_question"] = previous_goal
        return tool("goals", **args)
    selection = re.fullmatch(r"(?:what about |how about |i meant )?(?:the )?([\w -]{1,50}?) one[?!.]*", question)
    if selection and history and re.search(r"\b(?:goals?|emergency fund)\b", normalize_question(history[-1])):
        return tool("goals", name=selection[1])
    budget = budget_intent(question, history)
    if budget:
        intent, bucket = budget
        if intent is BudgetIntent.REMAINING:
            period = re.search(PERIOD, question)
            if period and period.group() != "this month":
                return LLMResponse(text="I can show what is left in your budget for this month. Which budget should I check: Needs, Wants, or Savings?")
            if not bucket:
                return LLMResponse(text=BUCKET_QUESTION)
            return tool("budget", bucket=bucket, remaining_first=True)
        return tool("budget", bucket=bucket, pace=intent is BudgetIntent.PACE)

    followup = spending_followup(question, history)
    if not followup and question.strip(" ?!.") in {"spending total", "spending totals", "total spending"}:
        for previous in reversed(history[-3:]):
            anchor = demo_reply(previous, today, private_search=private_search)
            if anchor.tool_calls and anchor.tool_calls[0].name == "merchant_spending":
                return anchor
    if followup:
        previous, updated = followup
        anchor = demo_reply(previous, today, private_search=private_search)
        if anchor.tool_calls and anchor.tool_calls[0].name in {"spending", "merchant_spending"}:
            if anchor.tool_calls[0].arguments.get("compare"):
                return LLMResponse(text="Do you want a spending total for that period, or to compare this month with last month?")
            return demo_reply(updated, today, private_search=private_search)
    if "available balance" in question:
        return LLMResponse(text="You can check Available Balance on your Dashboard. Try asking how much is left in your Wants budget.")
    top_category = bool(re.search(
        r"(?:biggest|largest|highest|top|most) (?:spending )?categor(?:y|ies)|"
        r"which categor(?:y|ies).{0,30}(?:most|highest)",
        question,
    ))
    category_breakdown = bool(re.search(r"\b(?:breakdown|break down|split|group|by category|by categories)\b", question)
                              and re.search(r"\b(?:categor(?:y|ies)|spending|expenses)\b", question))
    merchant_outflow = re.search(
        r"\bhow much (?:went|goes|has gone) to (.+?)(?=\s+(?:today|yesterday|(?:this|last) (?:week|month))\b|[?!;]|$)",
        question,
    )
    if top_category or category_breakdown or merchant_outflow or re.search(
        r"\b(?:spend|spent|spending|expenses?|outflows?|kharcha|compare|save more on food|"
        r"where (?:did|has) my money (?:go|gone)|how much did .+ cost me)\b", question,
    ):
        subject = re.search(
            r"\b(?:spend|spent|spending) (?:on|at) (.+?)"
            r"(?=\s+(?:today|yesterday|(?:this|last) (?:week|month)|in \w+ \d{4})\b|[?!;]|$)",
            question,
        )
        cost_subject = re.search(r"\bhow much did (.+?) cost me\b", question)
        subject = subject or cost_subject or merchant_outflow
        label = subject.group(1).strip(" .,") if subject else ""
        if label == "taxis":
            label = "taxi"
        if private_search and label:
            category_match = CATEGORIES.get(label)
            food = label == "food"
        else:
            category_match = next((name for alias, name in CATEGORIES.items() if re.search(rf"\b{re.escape(alias)}\b", question)), None)
            food = bool(re.search(r"\bfood\b", question)) and not category_match
        merchant = label if private_search and label and not (food or category_match) else None
        if label and not (food or category_match or merchant):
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
                    top=top_category, breakdown=category_breakdown,
                    food=food, category=category_match, recipe=bool(re.search(r"cook|recipe", question)),
                    food_tip="save more on food" in question)
    if question.strip(" !.?") in {"hi", "hello", "thanks", "thank you"}:
        return LLMResponse(text="Happy to help. Try asking how much you spent this week or how much is left in your Wants budget.")
    if private_search:
        return LLMResponse(text=UNKNOWN_REPLY)
    return LLMResponse(text="I can help with MoneyWise spending, budgets, subscriptions, and goals. Which would you like to check?")
