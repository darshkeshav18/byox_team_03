"""Free Gemini routing accepts only fixed, non-personal task labels."""

import json
from enum import Enum

from backend.database import Settings
from backend.services.chat.gemini_http import ProviderError, gemini_post
from backend.services.chat.llm.base import LLMResponse
from backend.services.chat.llm.gemini import CHAT_MODEL
from backend.services.chat_access import uses_free_routing


class GenericTask(Enum):
    COMPARE_PERIODS = "compare_spending"
    TOP_CATEGORY = "top_spending_category"
    BUDGET_PACE = "budget_pace"


def generic_task(response: LLMResponse) -> GenericTask | None:
    if len(response.tool_calls) != 1:
        return None
    call = response.tool_calls[0]
    if call.name == "spending":
        if call.arguments.get("compare"):
            return GenericTask.COMPARE_PERIODS
        if call.arguments.get("top"):
            return GenericTask.TOP_CATEGORY
    if call.name == "budget" and call.arguments.get("pace"):
        return GenericTask.BUDGET_PACE
    return None


class FreeGeminiRouter:
    def __init__(self, key: str, model: str = CHAT_MODEL):
        self._key = key
        self._model = model

    def should_clarify(self, task: GenericTask, *, timeout: float) -> bool:
        if not isinstance(task, GenericTask):
            raise TypeError("A fixed generic task is required")
        choices = [task.value, "clarify"]
        payload = {
            "systemInstruction": {"parts": [{"text": (
                "Classify this generic MoneyWise task. Return its operation if supported, "
                "or clarify if the task is ambiguous. Return only the selected operation."
            )}]},
            "contents": [{"role": "user", "parts": [{"text": task.value}]}],
            "generationConfig": {
                "maxOutputTokens": 128,
                "thinkingConfig": {"thinkingLevel": "LOW"},
                "responseMimeType": "application/json",
                "responseJsonSchema": {"type": "string", "enum": choices},
            },
        }
        result = gemini_post(self._key, f"{self._model}:generateContent", payload, timeout)
        try:
            parts = result["candidates"][0]["content"]["parts"]
            decision = json.loads("".join(
                part.get("text", "") for part in parts if not part.get("thought")
            ))
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise ProviderError("Unexpected Gemini routing response") from None
        if decision not in choices:
            raise ProviderError("Unknown Gemini routing response")
        return decision == "clarify"


def get_free_router(settings: Settings) -> FreeGeminiRouter | None:
    key = settings.gemini_api_key.get_secret_value().strip()
    if (
        uses_free_routing(settings)
        and key
        and settings.gemini_free_tier_confirmed
        and not settings.gemini_paid_service_confirmed
    ):
        return FreeGeminiRouter(key, settings.gemini_chat_model)
    return None
