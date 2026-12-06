"""Select the approved MoneyWise chat provider."""

from collections.abc import Callable

from backend.database import Settings
from backend.services.chat.llm.base import LLMProvider, LLMResponse
from backend.services.chat.llm.fake import FakeProvider


def get_provider(settings: Settings, demo_reply: Callable[[list[dict]], LLMResponse] | None = None) -> LLMProvider | None:
    if settings.llm_provider.strip().lower() == "fake":
        return FakeProvider(demo_reply=demo_reply)
    return None
