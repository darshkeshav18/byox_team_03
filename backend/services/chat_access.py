"""Access policy for the MoneyWise chat demo."""

from backend.database import get_settings
from backend.models import User


def can_use_chat(user: User) -> bool:
    return user.is_admin or get_settings().chat_public_enabled
