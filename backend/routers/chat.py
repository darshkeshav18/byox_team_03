"""Authenticated MoneyWise assistant endpoint."""

from datetime import date, datetime
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend.database import Settings, get_db, get_settings
from backend.models import ChatConsent, ChatUsage, User
from backend.routers.user_data import get_user_data
from backend.security import ApiError, get_current_user
from backend.services.chat.chat_logic import TOOLS, redact
from backend.services.chat.demo import demo_reply
from backend.services.chat.gemini_http import ProviderBusy, ProviderError
from backend.services.chat.help_content import search_help
from backend.services.chat.llm.base import LLMResponse
from backend.services.chat.llm.factory import get_provider
from backend.services.chat.llm.free_gemini import generic_task, get_free_router
from backend.services.chat.llm.gemini import GeminiProvider, INPUT_RATE, MAX_CHAT_COST, OUTPUT_RATE
from backend.services.chat.retrieval import lock_search_owner, merchant_spending, reconcile_batch, search_ledger
from backend.services.chat.usage import BUSY_MESSAGE, FREE_GEMINI_KIND, IST, reserve_slot
from backend.services.chat_access import can_use_chat, consent_matches_mode, uses_free_routing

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


class SearchIndexRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consentReceipt: str = Field(min_length=32, max_length=32)


class SearchRequest(SearchIndexRequest):
    corpus: Literal["ledger", "help"]
    query: str = Field(min_length=1, max_length=200)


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
    settings = get_settings()
    receipt = f"f-{uuid4().hex[:30]}" if uses_free_routing(settings) else uuid4().hex
    owner_id = user.id
    lock_search_owner(db, owner_id)
    consent = db.get(ChatConsent, owner_id)
    if consent is None or not consent_matches_mode(consent.receipt, settings):
        if consent is None:
            consent = ChatConsent(user_id=owner_id, receipt=receipt)
            db.add(consent)
        else:
            consent.receipt = receipt
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            consent = db.get(ChatConsent, owner_id)
            if consent is None or not consent_matches_mode(consent.receipt, settings):
                raise ApiError(409, "Your consent changed. Please try again") from None
    return {"receipt": consent.receipt}


@router.delete("/chat/consent")
def revoke_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owner_id = user.id
    lock_search_owner(db, owner_id)
    consent = db.get(ChatConsent, owner_id)
    if consent is not None:
        db.delete(consent)
        db.commit()
    return {"revoked": True}


def _require_search_consent(db: Session, owner_id: int, receipt: str) -> None:
    consent = db.get(ChatConsent, owner_id)
    if not uses_free_routing(get_settings()) or not receipt.startswith("f-") or consent is None or consent.receipt != receipt:
        raise ApiError(403, "Confirm your consent before searching MoneyWise")


@router.post("/chat/search/index")
def index_search_documents(
    payload: SearchIndexRequest,
    user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    _require_search_consent(db, user.id, payload.consentReceipt)
    return reconcile_batch(db, user.id, payload.consentReceipt)


@router.post("/chat/search")
def get_search_results(
    payload: SearchRequest,
    user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    _require_search_consent(db, user.id, payload.consentReceipt)
    matches = search_help(payload.query) if payload.corpus == "help" else search_ledger(
        db, user.id, payload.consentReceipt, payload.query,
    )
    return {"matches": matches}


def _route_free_chat(
    db: Session, settings: Settings, user_id: int, receipt: str,
    local_answer: LLMResponse, deadline: float,
) -> LLMResponse:
    task = generic_task(local_answer)
    provider = get_free_router(settings) if task is not None else None
    if provider is None or monotonic() >= deadline:
        return local_answer
    try:
        call_id = reserve_slot(db, user_id, settings, kind=FREE_GEMINI_KIND, receipt=receipt)
    except ApiError as error:
        if error.status_code == 429:
            return local_answer
        raise
    except OperationalError:
        db.rollback()
        return local_answer
    call = db.get(ChatUsage, call_id)
    remaining = min(2, deadline - monotonic())
    if remaining <= 0:
        call.status = "skipped"
        return local_answer
    try:
        clarify = provider.should_clarify(task, timeout=remaining)
    except ProviderError:
        call.status = "failed"
        return local_answer
    call.status = "ok"
    if clarify:
        return LLMResponse(text="Could you clarify which MoneyWise figure or date range you want to see?")
    return local_answer


@router.post("/chat")
def chat(
    payload: ChatRequest,
    current_user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    deadline = monotonic() + 10
    settings = get_settings()
    consent = db.get(ChatConsent, current_user.id)
    if consent is None or consent.receipt != payload.consentReceipt or not consent_matches_mode(consent.receipt, settings):
        raise ApiError(403, "Confirm your consent before using the AI Assistant")
    message = payload.message.strip()
    if len(payload.message) > 500:
        raise ApiError(400, "Use 500 characters or fewer")
    if not any(character.isalnum() for character in message):
        return {"reply": "What would you like to know about your MoneyWise finances?", "toolsUsed": []}
    today = datetime.now(IST).date()
    free = uses_free_routing(settings)
    provider = None if free else get_provider(settings, lambda messages: demo_reply(messages[-1]["content"], today))
    if provider is None and not free:
        raise ApiError(503, "Assistant is unavailable right now")
    hosted = isinstance(provider, GeminiProvider)
    user_id = current_user.id
    try:
        usage_id = reserve_slot(
            db, user_id, settings, receipt=payload.consentReceipt,
            cost=MAX_CHAT_COST if hosted else 0, apply_global_chat_limit=not free,
        )
    except OperationalError:
        db.rollback()
        raise ApiError(503, BUSY_MESSAGE) from None

    tools_used = []
    try:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        if free:
            local_answer = demo_reply(redact(message), today, private_search=True)
            response = _route_free_chat(db, settings, user_id, payload.consentReceipt, local_answer, deadline)
        else:
            history = [{"role": turn.role, "content": redact(turn.content)} for turn in payload.conversation]
            history.append({"role": "user", "content": redact(message)})
            response = provider.complete(history, set(TOOLS), timeout=remaining)
        reply = "" if hosted else response.text
        if response.tool_calls:
            request = response.tool_calls[0]
            if free and request.name == "help":
                answers = search_help(redact(message))
                reply = answers[0]["answer"] if answers else "I couldn't find an approved MoneyWise help entry for that question."
            elif free and request.name == "merchant_spending":
                reply = merchant_spending(db, user_id, payload.consentReceipt, today, request.arguments)
            else:
                handler = TOOLS.get(request.name)
                if handler is None or not isinstance(request.arguments, dict):
                    raise ValueError("Unknown or malformed tool call")
                data = {} if request.name == "help" else get_user_data(current_user, db).model_dump(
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
        usage = db.get(ChatUsage, usage_id)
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
