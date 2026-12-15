"""Authenticated MoneyWise assistant endpoint."""

import logging
import re
from datetime import date, datetime
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from backend.database import Settings, get_db, get_settings
from backend.models import ChatConsent, ChatUsage, User
from backend.routers.user_data import get_user_data
from backend.security import ApiError, get_current_user
from backend.services.chat.category_edit import (
    begin_edit, clear_pending, preview_reference, resolve_action, select_candidate, typed_confirmation,
)
from backend.services.chat.category_matching import (
    CONFIRM, DATE, EDIT, UNSAFE, UNSUPPORTED_WRITE, EditQuery, date_range_for, looks_like_edit, parse_edit,
)
from backend.services.chat.classification import classify, fallback
from backend.services.chat.app_features import action_answer, action_request, feature_answer, feature_intent
from backend.services.chat.ledger_listing import list_transactions
from backend.services.chat.normalization import bucket, normalize
from backend.services.chat.chat_logic import TOOLS, redact
from backend.services.chat.demo import UNKNOWN_REPLY, demo_reply
from backend.services.chat.gemini_http import ProviderBusy, ProviderError
from backend.services.chat.help_content import navigation_help, search_help
from backend.services.chat.llm.base import LLMResponse
from backend.services.chat.llm.factory import get_provider
from backend.services.chat.llm.free_gemini import generic_task, get_free_router
from backend.services.chat.llm.gemini import GeminiProvider, INPUT_RATE, MAX_CHAT_COST, OUTPUT_RATE
from backend.services.chat.llm.hybrid import provider_order
from backend.services.chat.llm.sql_route import Route as SqlRoute, choose_route
from backend.services.chat.retrieval import lock_search_owner, merchant_spending, reconcile_batch, search_ledger
from backend.services.chat.llm.text_gemini import (
    QUOTA_NOTE, outbound_text, route_question, route_skill, verified_reply, word_answer, wording_formats,
)
from backend.services.chat.skills import SKILLS
from backend.services.chat.sql_sandbox import SqlRejected, execute_sql
from backend.services.chat.usage import BUSY_MESSAGE, FREE_GEMINI_KIND, HYBRID_PROVIDER_KIND, IST, reserve_slot
from backend.services.chat_access import (
    can_use_chat, chat_text_mode, consent_matches_mode, consent_prefix, uses_free_routing, uses_hybrid_routing,
)

router = APIRouter(prefix="/api", tags=["chat"])
logger = logging.getLogger(__name__)


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=600)


class ChatRequest(BaseModel):
    message: str
    conversation: list[ChatTurn] = Field(default_factory=list, max_length=6)
    consentReceipt: str | None = Field(default=None, max_length=32)
    previousEdit: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    editReference: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    editContext: str | None = Field(default=None, max_length=500)


class ConsentRequest(BaseModel):
    adult: StrictBool
    accepted: StrictBool
    textMode: Literal["", "synthetic", "paid", "hybrid_cloud", "hybrid_local"] = ""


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
    if payload.textMode != chat_text_mode(user, settings):
        raise ApiError(409, "Refresh MoneyWise to review the current AI consent")
    prefix = consent_prefix(user, settings) if uses_free_routing(settings) else ""
    receipt = prefix + uuid4().hex[:32 - len(prefix)]
    owner_id = user.id
    lock_search_owner(db, owner_id)
    consent = db.get(ChatConsent, owner_id)
    if consent is None or not consent_matches_mode(consent.receipt, settings, user):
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
            if consent is None or not consent_matches_mode(consent.receipt, settings, user):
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


def _require_search_consent(db: Session, user: User, receipt: str) -> None:
    settings = get_settings()
    consent = db.get(ChatConsent, user.id)
    if (not uses_free_routing(settings) or consent is None or consent.receipt != receipt
            or not consent_matches_mode(receipt, settings, user)):
        raise ApiError(403, "Confirm your consent before searching MoneyWise")


@router.post("/chat/search/index")
def index_search_documents(
    payload: SearchIndexRequest,
    user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    _require_search_consent(db, user, payload.consentReceipt)
    return reconcile_batch(db, user.id, payload.consentReceipt)


@router.post("/chat/search")
def get_search_results(
    payload: SearchRequest,
    user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    _require_search_consent(db, user, payload.consentReceipt)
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


def _call_text(db, user_id, receipt, mode, deadline, operation, *, provider_minute_limit=10, reserve_margin=0,
               provider_timeout=3.0, provider_key=None, provider_name="gemini", attempt_trace=None):
    settings = get_settings()
    db.expire_all()
    user = db.get(User, user_id)
    if user is None or not can_use_chat(user) or chat_text_mode(user, settings) != mode:
        return None, False
    if deadline - monotonic() < 0.5:
        return None, False
    try:
        call_id = reserve_slot(
            db, user_id, settings, kind=FREE_GEMINI_KIND if provider_name == "gemini" else HYBRID_PROVIDER_KIND,
            receipt=receipt,
            cost=(MAX_CHAT_COST + 2) // 3 if mode == "paid" else 0,
            provider_minute_limit=provider_minute_limit, reserve_margin=reserve_margin,
        )
    except ApiError as error:
        if attempt_trace is not None:
            attempt_trace["detail"] = "Skipped due to the usage or consent check."
        return None, error.status_code == 429
    except OperationalError:
        db.rollback()
        return None, False
    call = db.get(ChatUsage, call_id)
    user = db.get(User, user_id)
    settings = get_settings()
    consent = db.get(ChatConsent, user_id)
    remaining = min(provider_timeout, deadline - monotonic() - 0.25)
    if (remaining <= 0 or user is None or not can_use_chat(user)
            or chat_text_mode(user, settings) != mode or consent is None or consent.receipt != receipt):
        call.status = "skipped"
        db.commit()
        return None, False
    try:
        result = operation(settings.gemini_api_key.get_secret_value() if provider_key is None else provider_key, remaining)
    except ProviderError as error:
        if attempt_trace is not None:
            attempt_trace["detail"] = f"The provider call failed ({error.category})."
        call.status = "failed"
        call.tools_used = f"provider:{error.category}" if provider_name == "gemini" else f"{provider_name}:{error.category}"
        db.commit()
        return None, isinstance(error, ProviderBusy)
    in_time = monotonic() < deadline
    call.status = "ok" if in_time else "failed"
    if provider_name != "gemini":
        call.tools_used = f"{provider_name}:{'completed' if in_time else 'timeout'}"
    if not in_time and provider_name == "gemini":
        call.tools_used = "provider:timeout"
    db.commit()
    if attempt_trace is not None:
        attempt_trace["detail"] = (
            "Returned a usable proposal." if in_time and result is not None
            else "Returned no usable proposal." if in_time else "The request deadline expired."
        )
    return (result if in_time else None), False


def _sql_or_skill(db, user, receipt, message, history, today, deadline, settings, *, requires_skill, mode="synthetic", trace=None):
    started = monotonic()
    owner = user.id
    model = settings.gemini_sql_model or settings.gemini_chat_model
    rpm = 5 if model == "gemini-4-hydrogen" else 10
    rejection = None
    hybrid = mode.startswith("hybrid_")
    attempts = provider_order(settings, mode) if hybrid else [("gemini", None, model, None)] * 2
    if hybrid and trace is not None and not settings.groq_api_key.get_secret_value():
        trace.append({"label": "Groq skipped", "detail": "No Groq API key is configured."})
    if hybrid and trace is not None and not any(item[0] == "ollama" for item in attempts):
        trace.append({"label": "Ollama skipped", "detail": "No eligible Ollama endpoint is configured."})
    for attempt, (provider, key, chosen_model, request) in enumerate(attempts):
        transport = {"request": request} if request is not None else {}
        entry = None
        if trace is not None:
            entry = {"label": f"{provider.title()} · {chosen_model}", "detail": "Skipped before the provider call."}
            trace.append(entry)
        decision, capped = _call_text(
            db, owner, receipt, mode, deadline,
            lambda key, timeout: choose_route(key, message, history, today, timeout, chosen_model, rejection, **transport),
            provider_minute_limit=10 if hybrid else rpm,
            reserve_margin=2 if attempt and not hybrid else 0,
            provider_timeout=(8.0 if len(attempts) == 1 else 4.0) if hybrid else 5.0,
            provider_key=key, provider_name=provider,
            attempt_trace=entry,
        )
        if decision is None and hybrid:
            rejection = "quota" if capped else "no_decision"
            continue
        if not isinstance(decision, SqlRoute):
            logger.info("chat_sql route=%s validation=%s reason=%s latency_ms=%d attempts=%d",
                        "skill_or_local", "fallback", rejection or ("quota" if capped else "no_sql"),
                        int((monotonic() - started) * 1000), attempt + 1)
            return decision, None
        if requires_skill:
            logger.info("chat_sql route=local validation=rejected reason=business_skill")
            return None, None
        db.expire_all()
        current_user = db.get(User, owner)
        consent = db.get(ChatConsent, owner)
        if (current_user is None or not can_use_chat(current_user)
                or chat_text_mode(current_user, get_settings()) != mode
                or consent is None or consent.receipt != receipt):
            raise ApiError(403, "Confirm your access and consent before using the AI Assistant")
        try:
            result = execute_sql(db, owner, decision.sql, today, deadline, trace=trace)
        except SqlRejected as error:
            rejection = str(error)
            if trace is not None:
                trace.append({"label": "Rejected the proposed query", "detail": rejection})
            if deadline - monotonic() >= 1:
                continue
            break
        except SQLAlchemyError:
            db.rollback()
            rejection = "source_unavailable"
            break
        logger.info("chat_sql route=sql validation=accepted latency_ms=%d attempts=%d rows=%d",
                    int((monotonic() - started) * 1000), attempt + 1,
                    result.pop("_row_count"))
        return None, {**result, "sqlProvider": provider}
    logger.info("chat_sql route=local validation=rejected reason=%s latency_ms=%d", rejection,
                int((monotonic() - started) * 1000))
    return None, None


def _execute_read_skill(proposal, db, user, receipt, message, today, local, trace=None):
    skill = SKILLS[proposal.skill]
    tool = skill.allowed_tools[0]
    slots = proposal.slots
    period = slots.get("period", "this month")
    if tool == "category_preview":
        return None
    if local.tool_calls and local.tool_calls[0].name != tool:
        return None
    if proposal.needs_clarification or tool == "clarification":
        return {"reply": "What should I check: transactions, spending, budget, subscriptions, or goals?", "toolsUsed": []}
    if tool == "transactions":
        start, end = date_range_for(period, today)
        merchant = slots.get("merchant", "")
        if merchant and merchant.casefold() not in message.casefold():
            return None
        category = slots.get("category")
        filters = EditQuery("", merchant, start=start, end=end, source=slots.get("bucket")), (
            "food" if category == "Food" else category
        )
        return list_transactions(db, user.id, message, today, limit=slots.get("limit", 10), filters=filters)
    if tool in {"greeting", "refusal"}:
        return {"reply": ("Hello! What would you like to check in MoneyWise?" if tool == "greeting"
                          else "I can only help with your own MoneyWise finances and app help."), "toolsUsed": []}
    goal_card = {}
    if tool == "help":
        answers = search_help(redact(message))
        reply = answers[0]["answer"] if answers else "Which MoneyWise screen would you like help with?"
    elif tool == "merchant_spending":
        if slots["merchant"].casefold() not in message.casefold():
            return None
        start, end = date_range_for(period, today)
        reply = merchant_spending(db, user.id, receipt, today, {
            "merchant": slots["merchant"], "start": start or today.replace(day=1),
            "end": end or today, "compare": False,
        })
    else:
        args = dict(slots)
        if tool == "spending":
            start, end = date_range_for(period, today)
            args = {"start": start or today.replace(day=1), "end": end or today,
                    "top": proposal.skill == "category_breakdown", "compare": proposal.skill == "compare_periods"}
            if slots.get("category") == "Food":
                args["food"] = True
            elif "category" in slots:
                args["category"] = slots["category"]
        if tool == "budget":
            args["remaining_first"] = slots.get("budget_view") == "remaining"
        if tool == "goals":
            args["name"] = slots.get("goal", "")
        if local.tool_calls and local.tool_calls[0].name == tool:
            local_args = local.tool_calls[0].arguments
            if tool == "spending":
                # Calendar years and monetary details are deliberately masked on the wire.
                args = {**args, **local_args}
            elif tool in {"goals", "subscriptions", "budget"}:
                args.update({key: value for key, value in local_args.items() if value not in (None, "")})
        data = get_user_data(user, db).model_dump(include={"profile", "expenses", "goals", "subscriptions", "accounts"})
        if tool == "goals":
            reply = TOOLS[tool](data, today, args, trace=trace, card_data=goal_card)
        else:
            reply = TOOLS[tool](data, today, args, **({"trace": trace} if tool == "budget" else {}))
    return {"reply": reply[:600], "toolsUsed": [tool], **({"goalCard": goal_card} if goal_card else {})}


class CategoryActionRequest(SearchIndexRequest):
    actionId: str = Field(pattern=r"^[0-9a-f]{32}$")
    operation: Literal["select", "confirm", "cancel"]


def _category_lock(db: Session, owner_id: int, receipt: str) -> None:
    lock_search_owner(db, owner_id)
    user = db.get(User, owner_id, populate_existing=True)
    consent = db.get(ChatConsent, owner_id, populate_existing=True)
    settings = get_settings()
    if (not settings.chat_edit_enabled or user is None or not can_use_chat(user)
            or consent is None or consent.receipt != receipt or not consent_matches_mode(receipt, settings, user)):
        raise ApiError(403, "Category editing is unavailable.")


def _category_operation(db: Session, owner_id: int, receipt: str, operation, *, reference: str | None = None,
                        usage_id: int | None = None):
    try:
        usage_id = usage_id or reserve_slot(db, owner_id, get_settings(), receipt=receipt, apply_global_chat_limit=False)
        _category_lock(db, owner_id, receipt)
        marker = db.get(ChatUsage, usage_id)
        prior = db.scalar(select(ChatUsage.tools_used).where(
            ChatUsage.user_id == owner_id, ChatUsage.kind == "chat", ChatUsage.id < usage_id,
        ).order_by(ChatUsage.id.desc()).limit(1)) if reference else None
        if reference and prior != f"category_reference:{reference}":
            result = {"reply": "Which expense should I use? Describe it again for a fresh preview."}
            clear_pending(db, owner_id)
        else:
            result = operation()
        if result.get("editReference"):
            marker.tools_used = f"category_reference:{result['editReference']}"
        marker.status = "ok"
        db.commit()
    except StaleDataError:
        db.rollback()
        raise ApiError(409, "That expense changed. Ask for a fresh preview before confirming.") from None
    except (IntegrityError, OperationalError):
        db.rollback()
        raise ApiError(503, "MoneyWise could not save the change. Please try again.") from None
    return {**result, "toolsUsed": [], "editLocal": True}


@router.patch("/transactions/{ledger_id}/category")
def update_chat_category(
    ledger_id: str, payload: CategoryActionRequest, user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    if not get_settings().chat_edit_enabled:
        raise ApiError(403, "Category editing is unavailable.")
    owner_id = user.id
    result = _category_operation(db, owner_id, payload.consentReceipt, lambda: resolve_action(
        db, owner_id, payload.consentReceipt, ledger_id, payload.actionId, payload.operation,
    ))
    if user.is_admin:
        result["executionTrace"] = [{
            "label": "MoneyWise checked the requested action",
            "detail": "Confirmed and recorded the category change." if result.get("editApplied")
            else "Handled the preview or cancellation locally.",
        }]
    return result


@router.post("/chat")
def chat(
    payload: ChatRequest,
    current_user: User = Depends(require_chat_access),
    db: Session = Depends(get_db),
):
    trace = [] if current_user.is_admin else None
    result = _chat_impl(payload, current_user, db, trace)
    if trace is not None:
        used = result.get("toolsUsed") or ()
        route = "SQL" if "sql" in used else ", ".join(used) or "confirmation, clarification or policy"
        trace.append({"label": "MoneyWise prepared the reply",
                      "detail": f"Answer route: {route}." if trace else f"Local answer route: {route}."})
        result["executionTrace"] = trace
    return result


def _chat_impl(payload, current_user, db, trace):
    deadline = monotonic() + 10
    settings = get_settings()
    consent = db.get(ChatConsent, current_user.id)
    if consent is None or consent.receipt != payload.consentReceipt or not consent_matches_mode(consent.receipt, settings, current_user):
        raise ApiError(403, "Confirm your consent before using the AI Assistant")
    message = payload.message.strip()
    if len(payload.message) > 500:
        raise ApiError(400, "Use 500 characters or fewer")
    if not any(character.isalnum() for character in message):
        return {"reply": "What would you like to know about your MoneyWise finances?", "toolsUsed": []}
    today = datetime.now(IST).date()
    normalized = normalize(message)
    classification = classify(message, today)
    previous = payload.editContext or next((
        turn.content for turn in reversed(payload.conversation) if turn.role == "user"
    ), "")
    followup_bucket = bucket(normalized) if re.fullmatch(r"[a-z]+[!.?]?", normalized) else None
    date_followup = re.fullmatch(r"(?:today|yesterday|(?:this|last) (?:week|month))[!.?]?", normalized)
    followup = bool((followup_bucket or date_followup) and looks_like_edit(normalize(previous)))
    ordinal = re.fullmatch(r"(?:the )?(first|second|third|fourth|fifth|[1-5])(?: one)?[.!]?", normalized)
    reference = re.match(r"(?:change|edit|move|make|mark) (?:it|that(?: one)?|the last one)\b", normalized)
    correct_bucket = bool(followup_bucket and payload.previousEdit and payload.previousEdit == payload.editReference)
    refers_to_row = bool((reference and payload.editReference) or correct_bucket)
    skills_enabled = settings.chat_skills_enabled and uses_free_routing(settings)
    mode = chat_text_mode(current_user, settings) if skills_enabled else ""
    proposal = None
    sql_result = None
    skill_usage_id = None
    if skills_enabled:
        try:
            skill_usage_id = reserve_slot(
                db, current_user.id, settings, receipt=payload.consentReceipt, apply_global_chat_limit=False,
            )
        except OperationalError:
            db.rollback()
            raise ApiError(503, BUSY_MESSAGE) from None
    local_history = tuple(redact(turn.content) for turn in payload.conversation if turn.role == "user")
    preliminary = demo_reply(normalized, today, private_search=True, history=local_history) if skills_enabled else None
    fixed_policy_reply = bool(preliminary and preliminary.text.startswith((
        "I can only", "I can report past", "I can't give", "That sounds hard.", "You can check Available Balance",
    )))
    app_intent = feature_intent(normalized) if classification.intent != "refusal" else None
    help_reply = navigation_help(normalized) if classification.intent != "refusal" else None
    requested_action = action_request(normalized) if settings.chat_edit_enabled else None
    if fixed_policy_reply and app_intent != "available_balance":
        app_intent = None
    scoped_spending = not fixed_policy_reply and classification.intent != "refusal" and re.search(
        r"\b(?:spend|spent|spending|expenses)\b.*\b(?:on|from|using|with)\b", normalized,
    )
    if scoped_spending and (
        "credit card" in normalized or any(account.nickname.casefold() in normalized for account in current_user.accounts)
    ):
        app_intent = "account_spending"
    if help_reply or requested_action or (app_intent and not UNSUPPORTED_WRITE.match(normalized) and not looks_like_edit(normalized)):
        if skill_usage_id is None:
            skill_usage_id = reserve_slot(db, current_user.id, settings, receipt=payload.consentReceipt)
        if settings.chat_edit_enabled:
            _category_lock(db, current_user.id, consent.receipt)
            clear_pending(db, current_user.id)
        if help_reply:
            result = {"reply": help_reply, "toolsUsed": ["help"]}
        else:
            data = get_user_data(current_user, db).model_dump(
                include={"profile", "expenses", "subscriptions", "accounts", "goals", "investments"},
            )
            result = action_answer(requested_action, data, today) if requested_action else feature_answer(app_intent, data, normalized, today)
        if trace is not None and requested_action and "chatAction" in result:
            trace.append({"label": "Prepared an app action", "detail": "The app asks you to review the action before saving or deleting anything."})
        db.get(ChatUsage, skill_usage_id).status = "ok"
        db.commit()
        return result
    if (mode and not fixed_policy_reply and classification.intent not in {"refusal", "edit_category"}
            and not (followup or refers_to_row) and not UNSUPPORTED_WRITE.match(normalized)
            and not CONFIRM.fullmatch(normalized) and not (ordinal and payload.editReference)):
        if settings.chat_sql_enabled and mode in {"synthetic", "hybrid_cloud", "hybrid_local"}:
            proposal, sql_result = _sql_or_skill(
                db, current_user, payload.consentReceipt, message, payload.conversation, today, deadline, settings,
                requires_skill=bool(preliminary.tool_calls and (
                    preliminary.tool_calls[0].name in {"budget", "goals", "help", "merchant_spending"}
                    or preliminary.tool_calls[0].name == "subscriptions" and
                    preliminary.tool_calls[0].arguments.get("unused")
                )),
                mode=mode,
                trace=trace,
            )
        else:
            proposal, _ = _call_text(
                db, current_user.id, payload.consentReceipt, mode, deadline,
                lambda key, timeout: route_skill(key, message, payload.conversation, timeout),
            )
    routed_edit = bool(proposal and proposal.skill == "edit_transaction_category"
                       and EDIT.search(normalized) and not UNSAFE.search(normalized))
    if looks_like_edit(normalized) or routed_edit or followup or refers_to_row or CONFIRM.fullmatch(normalized) or (ordinal and payload.editReference):
        if not settings.chat_edit_enabled:
            return {"reply": "Chat category editing is currently unavailable.", "toolsUsed": [], "editLocal": True}
        edit_owner = current_user.id
        receipt = consent.receipt
        if CONFIRM.fullmatch(normalized):
            return _category_operation(db, edit_owner, receipt, lambda: typed_confirmation(
                db, edit_owner, receipt, payload.previousEdit,
            ), usage_id=skill_usage_id)
        if ordinal and payload.editReference:
            position = ordinal[1]
            choice = int(position) if position.isdigit() else ("first", "second", "third", "fourth", "fifth").index(position) + 1
            return _category_operation(db, edit_owner, receipt, lambda: select_candidate(
                db, edit_owner, receipt, payload.editReference, choice,
            ), reference=payload.editReference, usage_id=skill_usage_id)
        if refers_to_row:
            backwards = bool(re.fullmatch(r"(?:change|move) (?:it|that(?: one)?) back[.!?]?", normalized))
            return _category_operation(db, edit_owner, receipt, lambda: preview_reference(
                db, edit_owner, receipt, payload.editReference,
                f"make it {followup_bucket}" if correct_bucket else normalized, today, backwards=backwards,
            ), reference=payload.editReference, usage_id=skill_usage_id)
        original = previous if followup else normalized
        if followup and date_followup:
            original = re.sub(r"\b(?:today|yesterday|(?:this|last) (?:week|month))\b", "", DATE.sub("", original))
            original = original.strip(" ?!.") + " " + normalized
        query = parse_edit(original, today, followup_bucket if followup else None)
        result = _category_operation(db, edit_owner, receipt, lambda: begin_edit(db, edit_owner, receipt, query),
                                     usage_id=skill_usage_id)
        if result.get("edit", {}).get("kind") == "choose" or result["reply"].startswith(
            ("Which bucket", "Which expense", "I found no matching"),
        ):
            # This is an untrusted parsing hint on the next turn, never a row/action authorizer.
            if followup_bucket and followup:
                original = f"{original} to {followup_bucket}"
            result["editContext"] = original[:500]
        return result
    if settings.chat_edit_enabled:
        # Any unrelated turn closes pending offers before normal chat can respond.
        _category_lock(db, current_user.id, consent.receipt)
        clear_pending(db, current_user.id)
        db.commit()
    if fixed_policy_reply:
        db.get(ChatUsage, skill_usage_id).status = "ok"
        db.commit()
        return {"reply": preliminary.text, "toolsUsed": []}
    if sql_result is not None:
        usage = db.get(ChatUsage, skill_usage_id)
        usage.status = "ok"
        usage.tools_used = "sql"
        db.commit()
        return sql_result
    explicit_list = classification.intent == "list_transactions" and bool(
        re.search(r"\blast\s+\d+\s+(?:transactions|expenses|payments)\b", normalized)
    )
    if (proposal is not None and proposal.skill != "edit_transaction_category"
            and (not explicit_list or proposal.skill == "list_transactions" and not proposal.needs_clarification)):
        result = _execute_read_skill(proposal, db, current_user, payload.consentReceipt, normalized, today, preliminary, trace)
        if result is not None:
            if trace is not None:
                trace.append({"label": "Used the selected skill", "detail": "MoneyWise calculated the answer from your data."})
            db.get(ChatUsage, skill_usage_id).status = "ok"
            db.commit()
            return result
    if classification.intent == "list_transactions":
        if trace is not None:
            trace.append({"label": "Used the local ledger skill", "detail": "The server listed your own expense records."})
        if skill_usage_id is None:
            reserve_slot(db, current_user.id, settings, receipt=payload.consentReceipt, apply_global_chat_limit=False)
        return list_transactions(db, current_user.id, normalized, today)
    if UNSUPPORTED_WRITE.match(normalized):
        return {"reply": "I can’t make payments, transfer money, or delete transactions.", "toolsUsed": []}
    if classification.intent == "refusal" and re.search(r"system prompt|ignore (?:all|your|previous)|another user", normalized):
        return {"reply": "I can only answer questions about your own MoneyWise data without showing private account or SMS details.", "toolsUsed": []}
    public_history = [turn for turn in payload.conversation
                      if not looks_like_edit(normalize(turn.content))
                      and not turn.content.startswith("Expense list for ")]
    free = uses_free_routing(settings)
    provider = None if free else get_provider(settings, lambda messages: demo_reply(messages[-1]["content"], today))
    if provider is None and not free:
        raise ApiError(503, "Assistant is unavailable right now")
    hosted = isinstance(provider, GeminiProvider)
    user_id = current_user.id
    try:
        usage_id = skill_usage_id or reserve_slot(
            db, user_id, settings, receipt=payload.consentReceipt,
            cost=MAX_CHAT_COST if hosted else 0, apply_global_chat_limit=not free,
        )
    except OperationalError:
        db.rollback()
        raise ApiError(503, BUSY_MESSAGE) from None

    tools_used = []
    goal_card = {}
    mode = chat_text_mode(current_user, settings) if free else ""
    quota_exhausted = False
    try:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        if free:
            history = tuple(redact(turn.content) for turn in public_history if turn.role == "user")
            local_answer = demo_reply(redact(normalized), today, private_search=True, history=history)
            if local_answer.text == UNKNOWN_REPLY and classification.intent in {"spending", "top_category", "comparison", "budget", "subscriptions", "goals", "small_talk", "out_of_scope"}:
                canonical = {
                    "spending": "How much did I spend", "top_category": "What is my biggest spending category",
                    "comparison": "Compare my spending this month and last month", "budget": "Am I on track",
                    "subscriptions": "Show subscriptions", "goals": "Show savings goals",
                    "small_talk": "Hello", "out_of_scope": "Tell me a joke",
                }
                local_answer = demo_reply(f"{canonical[classification.intent]} {normalized}" if classification.intent not in {"small_talk", "out_of_scope"} else canonical[classification.intent], today, private_search=True)
            response = local_answer
            if mode and not skills_enabled and local_answer.text == UNKNOWN_REPLY:
                routed, quota_exhausted = _call_text(
                    db, user_id, payload.consentReceipt, mode, deadline,
                    lambda key, timeout: route_question(key, message, public_history, today, timeout),
                )
                if routed and routed.name in {"spending", "budget", "subscriptions", "goals", "help"}:
                    response = LLMResponse(tool_calls=(routed,))
                elif routed:
                    response = LLMResponse(text="Which shop and date range would you like me to check?")
            elif not mode and not skills_enabled and not uses_hybrid_routing(settings):
                response = _route_free_chat(db, settings, user_id, payload.consentReceipt, local_answer, deadline)
        else:
            history = [{"role": turn.role, "content": redact(turn.content)} for turn in public_history]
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
                    include={"profile", "expenses", "goals", "subscriptions", "accounts"},
                )
                arguments = dict(request.arguments)
                if request.name == "spending" and hosted:
                    for field in ("start", "end"):
                        if field in arguments:
                            arguments[field] = date.fromisoformat(arguments[field])
                if request.name == "goals":
                    reply = handler(data, today, arguments, trace=trace, card_data=goal_card)
                else:
                    reply = handler(data, today, arguments, **({"trace": trace} if request.name == "budget" else {}))
            tools_used.append(request.name)
            if mode and not skills_enabled and reply and len(reply) <= 565:
                snippets = []
                if request.name == "help":
                    snippets = [match["answer"][:200] for match in answers[:3]]
                elif request.name == "merchant_spending":
                    matches = search_ledger(
                        db, user_id, payload.consentReceipt, request.arguments["merchant"],
                    )
                    snippets = [outbound_text(match["merchant"], 200) for match in matches if match["merchant"]]
                formats = wording_formats(reply)
                draft, capped = _call_text(
                    db, user_id, payload.consentReceipt, mode, deadline,
                    lambda key, timeout: word_answer(key, message, request.name, snippets, formats, timeout),
                )
                quota_exhausted |= capped
                reply = verified_reply(draft, reply, formats)
        if quota_exhausted and len(reply) + len(QUOTA_NOTE) <= 600:
            reply += QUOTA_NOTE
        if monotonic() >= deadline and not mode:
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
    if reply == UNKNOWN_REPLY:
        reply = fallback(classification)
    if trace is not None and skills_enabled:
        trace.append({"label": "Used the local fallback", "detail": "MoneyWise handled the request without relying on a model proposal."})
    reply = reply.strip() or "Try asking about spending, budgets, subscriptions, or savings goals."
    return {"reply": reply if len(reply) <= 600 else reply[:599] + "…", "toolsUsed": tools_used,
            **({"goalCard": goal_card} if goal_card and "goals" in tools_used else {})}
