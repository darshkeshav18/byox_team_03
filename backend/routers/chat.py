"""Authenticated MoneyWise assistant endpoint."""

from datetime import date, datetime
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend.database import get_db, get_settings
from backend.models import ChatConsent, ChatUsage, User
from backend.routers.user_data import get_user_data
from backend.security import ApiError, get_current_user
from backend.services.chat.chat_logic import TOOLS, redact
from backend.services.chat.demo import demo_reply
from backend.services.chat.gemini_http import ProviderBusy, ProviderError
from backend.services.chat.llm.factory import get_provider
from backend.services.chat.llm.gemini import GeminiProvider, INPUT_RATE, MAX_CHAT_COST, OUTPUT_RATE
from backend.services.chat.usage import BUSY_MESSAGE, IST, reserve_slot
from backend.services.chat_access import can_use_chat

router = APIRouter(prefix="/api", tags=["chat"])


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=600)


class ChatRequest(BaseModel):
    message: str
    conversation: list[ChatTurn] = Field(default_factory=list, max_length=6)
    consentReceipt: str | None = Field(default=None, max_length=32)


class ConsentRequest(BaseModel):
    adult: StrictBool
    accepted: StrictBool


def require_chat_access(current_user: User = Depends(get_current_user)) -> User:
    if not can_use_chat(current_user):
        raise ApiError(403, "The AI Assistant is not enabled for this account")
    return current_user


@router.put("/chat/consent")
def grant_consent(
    payload: ConsentRequest,
    user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    if not payload.adult or not payload.accepted:
        raise ApiError(400, "Confirm you are 18 or older and agree to AI processing")
    consent = db.get(ChatConsent, user.id)
    if consent is None:
        consent = ChatConsent(user_id=user.id)
        db.add(consent)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            consent = db.get(ChatConsent, user.id)
            if consent is None:
                raise ApiError(409, "Your consent changed. Please try again") from None
    return {"receipt": consent.receipt}


@router.delete("/chat/consent")
def revoke_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    consent = db.get(ChatConsent, user.id)
    if consent is not None:
        db.delete(consent)
        db.commit()
    return {"revoked": True}


@router.post("/chat")
def chat(
    payload: ChatRequest,
    current_user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    deadline = monotonic() + 10
    consent = db.get(ChatConsent, current_user.id)
    if consent is None or consent.receipt != payload.consentReceipt:
        raise ApiError(403, "Confirm your consent before using the AI Assistant")
    message = payload.message.strip()
    if len(payload.message) > 500:
        raise ApiError(400, "Use 500 characters or fewer")
    if not any(character.isalnum() for character in message):
        return {"reply": "What would you like to know about your MoneyWise finances?", "toolsUsed": []}
    today = datetime.now(IST).date()
    settings = get_settings()
    provider = get_provider(settings, lambda messages: demo_reply(messages[-1]["content"], today))
    if provider is None:
        raise ApiError(503, "Assistant is unavailable right now")
    hosted = isinstance(provider, GeminiProvider)
    user_id = current_user.id
    try:
        usage_id = reserve_slot(
            db, user_id, settings, receipt=payload.consentReceipt,
            cost=MAX_CHAT_COST if hosted else 0,
        )
    except OperationalError:
        db.rollback()
        raise ApiError(503, BUSY_MESSAGE) from None

    history = [{"role": turn.role, "content": redact(turn.content)} for turn in payload.conversation]
    history.append({"role": "user", "content": redact(message)})
    tools_used = []
    usage = db.get(ChatUsage, usage_id)
    try:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        response = provider.complete(history, set(TOOLS), timeout=remaining)
        reply = "" if hosted else response.text
        if response.tool_calls:
            request = response.tool_calls[0]
            handler = TOOLS.get(request.name)
            if handler is None or not isinstance(request.arguments, dict):
                raise ValueError("Unknown or malformed tool call")
            if request.name == "help":
                data = {}
            else:
                data = get_user_data(current_user, db).model_dump(
                    include={"profile", "expenses", "goals", "subscriptions"},
                )
            arguments = dict(request.arguments)
            if request.name == "spending" and hosted:
                for field in ("start", "end"):
                    if field in arguments:
                        arguments[field] = date.fromisoformat(arguments[field])
            reply = handler(data, today, arguments)
            tools_used.append(request.name)
        if monotonic() >= deadline:
            raise TimeoutError
        usage.status = "ok"
        usage.tools_used = ",".join(tools_used)
        usage.input_tokens = response.input_tokens
        usage.output_tokens = response.output_tokens
        if hosted and all(isinstance(value, int) and value >= 0 for value in (response.input_tokens, response.output_tokens)):
            usage.cost_microusd = (response.input_tokens * INPUT_RATE + response.output_tokens * OUTPUT_RATE + 9) // 10
        db.commit()
    except (ProviderError, TimeoutError, ValueError, TypeError) as error:
        db.rollback()
        usage = db.get(ChatUsage, usage_id)
        usage.status = "failed"
        db.commit()
        if isinstance(error, ProviderBusy):
            raise ApiError(429, BUSY_MESSAGE) from None
        raise ApiError(503, "Assistant is unavailable right now. Please try again") from None
    reply = reply.strip() or "Try asking about spending, budgets, subscriptions, or savings goals."
    return {"reply": reply if len(reply) <= 600 else reply[:599] + "…", "toolsUsed": tools_used}
