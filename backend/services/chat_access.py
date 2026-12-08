"""Access policy for the MoneyWise chat demo."""

from backend.database import Settings, get_settings
from backend.models import User


def can_use_chat(user: User) -> bool:
    return user.is_admin or get_settings().chat_public_enabled


def uses_free_routing(settings: Settings) -> bool:
    return settings.llm_provider.strip().lower() == "gemini_free"


def consent_matches_mode(receipt: str, settings: Settings) -> bool:
    return receipt.startswith("f-") == uses_free_routing(settings)
