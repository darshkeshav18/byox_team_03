"""Server-side access control for the live Workstream B demo panel and routes."""

from backend.database import Settings, get_settings
from backend.models import User


def is_demo_user(user: User | None, settings: Settings | None = None) -> bool:
    """Return True only when DEMO_MODE_ENABLED is true and the exact username is allowlisted."""
    if user is None:
        return False
    cfg = settings or get_settings()
    if not cfg.demo_mode_enabled:
        return False
    allowed = cfg.demo_allowed_username_list
    if not allowed:
        return False
    return user.username_lower in allowed
