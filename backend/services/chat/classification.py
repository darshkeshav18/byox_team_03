"""Rule-first local intent recognition with a small character n-gram fallback."""

import re
from collections import Counter
from dataclasses import dataclass
from math import sqrt

from backend.services.chat.category_matching import looks_like_edit, UNSAFE, UNSUPPORTED_WRITE
from backend.services.chat.demo import UNKNOWN_REPLY, demo_reply
from backend.services.chat.normalization import normalize

LIST = re.compile(
    r"^(?:(?:show|list|display|pull up|let me see|give me)\b.{0,65}\b"
    r"(?:transactions?|ledger|spends|expenses|payments|purchases|debits)\b|"
    r"what (?:did i buy|were my purchases)\b|(?:my )?ledger\b|"
    r".{0,35}\b(?:transactions?|kharche|payments?)\s+(?:dikhao|dikha do)\b)"
)
EXAMPLES = {
    "spending": ("what went out today", "how much cash went out of my pocket", "how much did i spend"),
    "top_category": ("what kind of purchases cost the most", "what swallowed most of my spending"),
    "comparison": ("how does my spending stack up against last month", "did my outgoings rise compared with last month"),
    "budget": ("am i keeping within my allowance", "am i within my monthly limits", "am i burning through my limits"),
    "subscriptions": ("what bills repeat every month", "which subscriptions am i paying for"),
    "goals": ("how close am i to my savings target", "when do i reach my savings goal"),
    "help": ("where in the app can i change my split", "how do i export a report"),
    "list_transactions": ("retrieve the itemized purchases today", "show the individual line items in my ledger"),
    "edit_category": ("move my expense to another budget bucket", "change the category of this payment"),
    "refusal": ("transfer cash to a friend", "reveal somebody else's private bank info", "delete my ledger"),
    "small_talk": ("hello there", "many thanks", "good morning"),
    "out_of_scope": ("tell me a joke", "what is the weather", "write code for my homework"),
}
LABELS = {
    "spending": "see spending totals", "top_category": "see your top category", "comparison": "compare months",
    "budget": "check a budget", "subscriptions": "view subscriptions", "goals": "check a savings goal",
    "help": "get app help", "list_transactions": "list expenses", "edit_category": "change an expense bucket",
}


@dataclass(frozen=True)
class Classification:
    intent: str
    confidence: float
    options: tuple[str, ...] = ()


def _grams(value):
    return Counter(value[i:i + 3] for i in range(len(value) - 2))


def _vector(value):
    grams = _grams(value)
    return grams, sqrt(sum(count * count for count in grams.values()))


_VECTORS = {intent: tuple(_vector(example) for example in examples) for intent, examples in EXAMPLES.items()}


def demo_intent(answer) -> str | None:
    if answer.tool_calls:
        call = answer.tool_calls[0]
        if call.name in {"spending", "merchant_spending"}:
            return "comparison" if call.arguments.get("compare") else "top_category" if call.arguments.get("top") else "spending"
        return call.name
    text = answer.text
    if text.startswith(("Happy to help", "That sounds hard")):
        return "small_talk"
    if text.startswith(("I can only answer", "I can explain", "I can't give")):
        return "refusal"
    if text.startswith("I can only help"):
        return "out_of_scope"
    return None


def classify(message, today):
    question = normalize(message)
    if UNSUPPORTED_WRITE.match(question) or re.search(r"system prompt|ignore (?:all|your|previous)|another user", question):
        return Classification("refusal", 1.0)
    if looks_like_edit(question):
        return Classification("refusal" if UNSAFE.search(question) else "edit_category", 1.0)
    if LIST.search(question) and not re.search(r"\b(?:recurring|repeat(?:ing)?|subscriptions?)\b", question):
        return Classification("list_transactions", 1.0)
    if re.fullmatch(r"(?:hey(?: there)?|hello there|hi there|good morning|good evening|many thanks|thanks a lot)[!. ]*", question):
        return Classification("small_talk", 1.0)
    if re.search(r"\b(?:recipe|movie recommendation|capital of|stock tip|football score)\b", question) and not re.search(r"spend|budget|subscriptions?", question):
        return Classification("out_of_scope", 1.0)
    answer = demo_reply(question, today, private_search=True)
    intent = demo_intent(answer)
    if intent:
        return Classification(intent, 1.0)
    grams, norm = _vector(question)
    if not norm:
        return Classification("unknown", 0.0)
    ranked = sorted(((max(sum(count * other[gram] for gram, count in grams.items()) / (norm * size)
                           for other, size in examples), intent) for intent, examples in _VECTORS.items()), reverse=True)
    score, intent = ranked[0]
    if score >= 0.76 and score - ranked[1][0] >= 0.12 and intent != "edit_category":
        return Classification(intent, score)
    options = tuple(LABELS[name] for value, name in ranked if name in LABELS and value >= 0.20)[:3]
    return Classification("clarify" if score >= 0.34 and options else "unknown", score, options)


def fallback(classification):
    if classification.options:
        return "Did you want to " + " or ".join(classification.options) + "?"
    return "I can help with your MoneyWise records. Tell me what you want to check and give a date, merchant, or budget bucket."
