"""Evaluate the fixed synthetic utterances with no network or real ledger."""

import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from types import ModuleType

from backend.services.chat import category_matching
from backend.services.chat.classification import classify, demo_intent
from backend.services.chat.demo import demo_reply
from backend.services.chat.ledger_listing import list_filters
from backend.services.chat.normalization import normalize, bucket

TODAY = date(2026, 12, 9)
DATASET = Path(__file__).parent / "tests" / "fixtures" / "chat_understanding.json"
BASE_COMMIT = "c55e558"


def load_baseline():
    name = "_moneywise_category_parser_baseline"
    module = ModuleType(name)
    sys.modules[name] = module
    source = subprocess.check_output(
        ["git", "show", f"{BASE_COMMIT}:backend/services/chat/category_matching.py"], encoding="utf-8",
    )
    exec(compile(source, f"{BASE_COMMIT}/category_matching.py", "exec"), module.__dict__)
    return module


def _period(start, end):
    for name in ("today", "yesterday", "this week", "last week", "this month", "last month"):
        if category_matching.date_range_for(name, TODAY) == (start, end):
            return name.replace(" ", "_")
    return None


def _edit_slots(query):
    if isinstance(query, str):
        return {}
    return {"merchant": query.merchant, "amount": str(query.amount), "period": _period(query.start, query.end),
            "source": query.source, "target": query.target, "recent": str(query.recent).lower()}


def _read_slots(text, *, current=False):
    question = normalize(text) if current else text
    reply = demo_reply(question, TODAY, private_search=True)
    if not reply.tool_calls:
        return {}
    call = reply.tool_calls[0]
    args = call.arguments
    return {"merchant": args.get("merchant"), "category": args.get("category"),
            "food": str(args.get("food", False)).lower(), "bucket": args.get("bucket"),
            "period": _period(args.get("start"), args.get("end"))}


def _predict(text, baseline=None):
    if baseline is not None:
        if baseline.looks_like_edit(text):
            if baseline.UNSAFE.search(text):
                return "refusal", {}
            return "edit_category", _edit_slots(baseline.parse_edit(text, TODAY))
        if baseline.UNSUPPORTED_WRITE.match(text):
            return "refusal", {}
        return demo_intent(demo_reply(text, TODAY, private_search=True)) or "unknown", _read_slots(text)

    intent = classify(text, TODAY).intent
    if intent == "edit_category":
        return intent, _edit_slots(category_matching.parse_edit(text, TODAY))
    if intent == "list_transactions":
        filters = list_filters(text, TODAY)
        if not isinstance(filters, str):
            query, category = filters
            return intent, {"merchant": query.merchant, "category": category, "bucket": query.source,
                            "period": _period(query.start, query.end)}
    slots = _read_slots(text, current=True)
    if intent == "budget" and not slots and bucket(normalize(text)):
        slots = {"bucket": bucket(normalize(text))}
    return intent, slots


def evaluate(records, baseline=None):
    intent_ok = slot_ok = slots_total = risky_previews = 0
    confusion = Counter()
    for record in records:
        expected, slots = record["intent"], record["slots"]
        actual, extracted = _predict(record["text"], baseline)
        intent_ok += actual == expected
        slots_total += len(slots)
        slot_ok += sum(actual == expected and extracted.get(key) == value for key, value in slots.items())
        if actual != expected:
            confusion[expected, actual] += 1
        if actual == "edit_category" and extracted and (
            expected != "edit_category" or any(extracted.get(key) != value for key, value in slots.items())
        ):
            risky_previews += 1
    return {
        "intent": (intent_ok, len(records)), "slots": (slot_ok, slots_total),
        "risky_previews": risky_previews,
        "confusion": {f"{expected} -> {actual}": count for (expected, actual), count in confusion.most_common()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help=f"Compare with historical commit {BASE_COMMIT}.")
    args = parser.parse_args()
    records = json.loads(DATASET.read_text(encoding="utf-8"))
    baseline = load_baseline() if args.baseline else None
    for split in ("development", "held_out"):
        subset = [record for record in records if record["split"] == split]
        if baseline:
            print(split, "before", evaluate(subset, baseline))
        print(split, "after", evaluate(subset))


if __name__ == "__main__":
    main()
