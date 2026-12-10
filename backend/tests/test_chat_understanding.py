import json
from collections import Counter

from backend.evaluate_chat_understanding import DATASET, evaluate


def test_chat_understanding_held_out_floor():
    records = json.loads(DATASET.read_text(encoding="utf-8"))
    assert len(set(record["text"] for record in records)) == len(records)
    assert min(Counter(record["intent"] for record in records).values()) >= 40
    held_out = [record for record in records if record["split"] == "held_out"]
    assert min(Counter(record["intent"] for record in held_out).values()) >= 12
    result = evaluate(held_out)
    correct, total = result["intent"]
    slot_correct, slots = result["slots"]
    # Floors allow small changes in ambiguity handling but catch a class-wide regression.
    assert correct / total >= 0.90, result
    assert slot_correct / slots >= 0.95, result
    assert result["risky_previews"] == 0, result
