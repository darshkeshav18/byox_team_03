"""Small, deterministic normalizer for MoneyWise requests."""

import re
import unicodedata
from difflib import SequenceMatcher

BUCKET_ALIASES = {
    "need": "Needs", "needs": "Needs", "essential": "Needs", "essentials": "Needs",
    "want": "Wants", "wants": "Wants", "wan": "Wants", "wnats": "Wants",
    "saving": "Savings", "savings": "Savings", "save": "Savings",
}


def normalize(message: str) -> str:
    text = unicodedata.normalize("NFKC", message).casefold().replace("’", "'")
    text = re.sub(r"\btoday(?:'s|s)\b|\baaj(?: ka| ke| ki)?\b", "today", text)
    text = re.sub(r"\byesterday(?:'s|s)\b", "yesterday", text)
    text = re.sub(r"\b(?:chnage|chagne)\b", "change", text)
    text = re.sub(r"\b(?:transac(?:it|ti)ons|transection)s?\b", "transactions", text)
    text = re.sub(r"\b(?:is mahine|iss mahine)\b", "this month", text)
    text = re.sub(r"\b(?:pichle hafte|last hafte)\b", "last week", text)
    text = re.sub(r"\b(?:pichla|pichli)\b", "last", text)
    text = re.sub(r"\b(?:inr|rs\.?)[ ]*(?=\d)|\brupees?\s+(?=\d)", "₹", text)
    text = re.sub(r"(\d)\s*(?:rupees?|wala|wali|wale)\b", r"\1", text)
    text = re.sub(r"^\s*(?:(?:hey|hi|please|pls|can you|could you|would you)[, ]+)+", "", text)
    text = re.sub(r"^\s*get me\b", "show", text)
    return " ".join(text.split())


def fuzzy_choice(value: str, choices, threshold: float = 0.89, margin: float = 0.08) -> str | None:
    """Use exact matches first. Short fragments and near-ties must clarify."""
    entries = sorted(set(choices))
    if value in entries:
        return value
    if len(value) < 5:
        return None
    scores = sorted(((SequenceMatcher(None, value, entry, autojunk=False).ratio(), entry)
                     for entry in entries if len(entry) >= 5), reverse=True)
    if scores and scores[0][0] >= threshold and (len(scores) == 1 or scores[0][0] - scores[1][0] >= margin):
        return scores[0][1]
    return None


def bucket(value: str) -> str | None:
    key = value.strip(" ?.!,")
    guess = fuzzy_choice(key, BUCKET_ALIASES, threshold=0.84)
    return BUCKET_ALIASES.get(guess)
