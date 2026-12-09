"""Load trusted skill definitions and validate the model's routing proposal."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.services.chat.category_matching import BUCKETS, CATEGORIES

TOOLS_BY_SKILL = {
    "spending_summary": "spending", "category_breakdown": "spending",
    "compare_periods": "spending", "list_transactions": "transactions",
    "budget_status": "budget", "subscriptions": "subscriptions", "goals": "goals",
    "merchant_spending": "merchant_spending", "help": "help",
    "edit_transaction_category": "category_preview", "out_of_scope": "refusal",
    "small_talk": "greeting", "clarify": "clarification",
}
PERIODS = ("today", "yesterday", "this week", "last week", "this month", "last month")
SLOTS = {
    "period": PERIODS, "bucket": BUCKETS, "category": (*CATEGORIES.values(), "Food"),
    "budget_view": ("remaining", "pace", "overview"),
}
TEXT_SLOTS = {"goal", "merchant"}


class Skill(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str
    description: str = Field(min_length=1, max_length=120)
    intents: list[str] = Field(min_length=1)
    required: list[str]
    optional: list[str]
    allowed_tools: list[str] = Field(min_length=1)
    write: bool
    confirm_required: bool
    llm_phrasing: bool
    examples: list[str] = Field(min_length=1)


def load_skills(root: Path) -> dict[str, Skill]:
    skills = {}
    for file in sorted(root.glob("*/SKILL.md")):
        prefix, header, procedure = file.read_text(encoding="utf-8").split("---", 2)
        skill = Skill.model_validate_json(header)
        slots = skill.required + skill.optional
        if (prefix.strip() or not procedure.strip() or skill.name != file.parent.name
                or skill.allowed_tools != [TOOLS_BY_SKILL.get(skill.name)]
                or skill.write != (skill.name == "edit_transaction_category")
                or skill.confirm_required != skill.write or skill.llm_phrasing
                or len(set(slots)) != len(slots)
                or set(slots) - (SLOTS.keys() | TEXT_SLOTS | {"unused", "limit"})):
            raise ValueError(f"Invalid chat skill: {file.parent.name}")
        skills[skill.name] = skill
    if skills.keys() != TOOLS_BY_SKILL.keys():
        raise ValueError("Chat skill set is incomplete")
    return skills


SKILLS = load_skills(Path(__file__).resolve().parents[2] / "skills")


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    skill: str
    slots: dict[str, str | int | bool]
    confidence: float = Field(ge=0, le=1)
    needs_clarification: bool
    clarification_question: str | None = Field(max_length=180)


def validate_proposal(raw: str) -> Proposal | None:
    try:
        proposal = Proposal.model_validate_json(raw)
    except ValidationError:
        return None
    skill = SKILLS.get(proposal.skill)
    if skill is None or proposal.confidence < 0.75:
        return None
    if proposal.slots.keys() - set(skill.required + skill.optional):
        return None
    if not proposal.needs_clarification and set(skill.required) - proposal.slots.keys():
        return None
    for key, value in proposal.slots.items():
        if key in SLOTS and value not in SLOTS[key]:
            return None
        if key in TEXT_SLOTS and (not isinstance(value, str) or len(value) > 80
                                  or not all(c.isalnum() or c in " &.-'" for c in value) or not value.strip()):
            return None
        if key == "unused" and type(value) is not bool:
            return None
        if key == "limit" and (type(value) is not int or not 1 <= value <= 10):
            return None
    return proposal


def skill_index() -> list[dict]:
    return [
        {"name": skill.name, "description": skill.description,
         "required": skill.required, "optional": skill.optional}
        for skill in SKILLS.values()
    ]
