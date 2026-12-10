"""Select the approved MoneyWise chat provider."""

from collections.abc import Callable

from backend.database import Settings
from backend.services.chat.llm.base import LLMProvider, LLMResponse
from backend.services.chat.llm.fake import FakeProvider
from backend.services.chat.llm.gemini import GeminiProvider


def get_provider(settings: Settings, demo_reply: Callable[[list[dict]], LLMResponse] | None = None) -> LLMProvider | None:
    name = settings.llm_provider.strip().lower()
    if name == "fake":
        return FakeProvider(demo_reply=demo_reply)
    key = settings.gemini_api_key.get_secret_value().strip()
    if name == "gemini" and settings.gemini_paid_service_confirmed and key:
        return GeminiProvider(key, settings.gemini_chat_model)
    return None
