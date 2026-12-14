"""Recognize narrowly scoped finance intents and resolve short follow-ups."""

import re
from enum import Enum

BUCKET_QUESTION = "Which budget should I check for this month: Needs, Wants, or Savings?"
BUCKET = r"\b(needs|wants|savings)\b"
PERIOD = r"\b(?:today|yesterday|(?:this|last|next) (?:month|week)|in [a-z]+ \d{4})\b"
_BUCKET_ONLY = re.compile(r"(?:and |what about |how about |for |actually,? |no,? )?(?:my )?(needs|wants|savings)[?!. ]*")
_PERIOD_ONLY = re.compile(r"(?:and |what about |how about |actually,? |no,? )?(" + PERIOD + r")[?!. ]*")
_REMAINING = re.compile(
    r"\b(?:how much(?: money)? (?:more )?(?:can|could) (?:i|we) (?:still )?spend"
    r"|(?:money|budget|much|what(?:'s| is)) (?:money )?(?:is |do i have )?(?:left|remaining) to spend"
    r"|(?:how much|what(?:'s| is)) (?:is )?(?:left|remaining) in (?:my |the )?(?:needs|wants|savings)\b"
    r"|(?:room|headroom|leeway) (?:is )?(?:left |remaining )?(?:in|for|to spend)\b"
    r"|(?:left|remaining) (?:in |for )?(?:my )?(?:budget|needs|wants|savings)\b"
    r"|(?:budget|needs|wants|savings) (?:do i have )?(?:left|remaining)\b"
    r"|kitna(?: paisa)? (?:aur )?(?:kharch (?:kar sakta|kar sakti)|bacha))"
)
_PACE = re.compile(r"\b(?:on track|ahead of pace|over budget|spending too (?:fast|quickly)|burning through my budget)\b")
_BUDGET = re.compile(r"\bbudget\b|" + BUCKET)
_LEDGER_COUNT = re.compile(r"\b(?:count|how many)\b.*\b(?:entries|transactions|payments|expenses)\b")


class BudgetIntent(Enum):
    REMAINING = "budget_remaining"
    PACE = "budget_pace"
    OVERVIEW = "budget_overview"


def normalize_question(message: str) -> str:
    return " ".join(message.casefold().replace("’", "'").split())


def bucket_names(question: str) -> set[str]:
    return {name.title() for name in re.findall(BUCKET, normalize_question(question))}


def budget_intent(question: str, history: tuple[str, ...]) -> tuple[BudgetIntent, str | None] | None:
    buckets = bucket_names(question)
    previous = tuple(normalize_question(turn) for turn in history[-3:])
    if _REMAINING.search(question):
        if not buckets:
            for turn in reversed(previous):
                if not (_BUDGET.search(turn) or _REMAINING.search(turn)):
                    break
                buckets = bucket_names(turn)
                if buckets or not _REMAINING.search(turn):
                    break
        intent = BudgetIntent.REMAINING
    elif _BUCKET_ONLY.fullmatch(question):
        # Only skip earlier bucket replies. A topic change ends the chain.
        anchor = next((turn for turn in reversed(previous) if not _BUCKET_ONLY.fullmatch(turn)), "")
        intent = BudgetIntent.REMAINING if _REMAINING.search(anchor) else BudgetIntent.OVERVIEW
    elif _PACE.search(question):
        intent = BudgetIntent.PACE
    elif _BUDGET.search(question) and not _LEDGER_COUNT.search(question):
        intent = BudgetIntent.OVERVIEW
    else:
        return None
    return intent, next(iter(buckets)) if len(buckets) == 1 else None


def spending_followup(question: str, history: tuple[str, ...]) -> tuple[str, str] | None:
    correction = _PERIOD_ONLY.fullmatch(question)
    if not correction:
        return None
    for turn in reversed(history[-3:]):
        previous = normalize_question(turn)
        if not _PERIOD_ONLY.fullmatch(previous):
            return previous, f"{correction[1]} {re.sub(PERIOD, '', previous)}"
    return None
