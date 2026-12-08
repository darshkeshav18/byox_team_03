"""Access policy for the MoneyWise chat demo."""

from backend.database import Settings, get_settings
from backend.models import User


def can_use_chat(user: User) -> bool:
    return user.is_admin or get_settings().chat_public_enabled


def uses_free_routing(settings: Settings) -> bool:
    return settings.llm_provider.strip().lower() == "gemini_free"


def chat_text_mode(user: User, settings: Settings) -> str:
    if not uses_free_routing(settings) or not settings.gemini_api_key.get_secret_value():
        return ""
    if settings.gemini_paid_service_confirmed:
        return "paid"
    allowlist = {name.strip() for name in settings.chat_text_allowlist.split(",") if name.strip()}
    return "synthetic" if settings.gemini_free_tier_confirmed and user.username in allowlist else ""


def consent_prefix(user: User, settings: Settings) -> str:
    return {"paid": "f-p2-", "synthetic": "f-s2-"}.get(chat_text_mode(user, settings), "f-")


def consent_matches_mode(receipt: str, settings: Settings, user: User) -> bool:
    if not uses_free_routing(settings):
        return not receipt.startswith("f-")
    prefix = consent_prefix(user, settings)
    return receipt.startswith(prefix) and (prefix != "f-" or not receipt.startswith(("f-s2-", "f-p2-")))
