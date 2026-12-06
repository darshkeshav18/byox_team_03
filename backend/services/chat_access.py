"""Access policy for the MoneyWise chat demo."""

from backend.models import User


def can_use_chat(user: User) -> bool:
    return user.is_admin
