"""Authenticated MoneyWise assistant endpoint."""

from fastapi import APIRouter, Depends

from backend.models import User
from backend.security import ApiError, get_current_user
from backend.services.chat_access import can_use_chat

router = APIRouter(prefix="/api", tags=["chat"])


def require_chat_access(current_user: User = Depends(get_current_user)) -> User:
    if not can_use_chat(current_user):
        raise ApiError(403, "The AI Assistant is currently available to admins only")
    return current_user


@router.post("/chat")
def chat(current_user: User = Depends(require_chat_access)):
    raise ApiError(503, "Assistant is unavailable right now")
