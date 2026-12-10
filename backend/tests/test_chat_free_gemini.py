"""The unpaid Gemini boundary only accepts prewritten task labels."""

from datetime import datetime

import httpx
import pytest

from backend.database import Settings, get_settings
from backend.models import ChatConsent, ChatUsage, User
from backend.services.chat.embeddings import get_embedder
from backend.services.chat.gemini_http import ProviderError
from backend.services.chat.llm import free_gemini
from backend.services.chat.llm.free_gemini import FreeGeminiRouter, get_free_router
from backend.services.chat.usage import FREE_GEMINI_KIND, IST
from backend.tests.test_chat import register
from backend.tests.test_phase2_auth_sync import client_and_db


@pytest.fixture()
def free_settings(monkeypatch):
    monkeypatch.setenv("CHAT_SKILLS_ENABLED", "false")
    monkeypatch.setenv("LLM_PROVIDER", "gemini_free")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    monkeypatch.setenv("CHAT_PUBLIC_ENABLED", "true")
    monkeypatch.setenv("GEMINI_FREE_TIER_CONFIRMED", "true")
    monkeypatch.setenv("GEMINI_PAID_SERVICE_CONFIRMED", "false")
    monkeypatch.setenv("CHAT_DAILY_GLOBAL_LIMIT", "1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def grant(client, headers):
    response = client.put("/api/chat/consent", headers=headers, json={"adult": True, "accepted": True})
    assert response.status_code == 200
    return response.json()["receipt"]


def seed(client, headers, amount):
    expense = {
        "amount": amount, "bucket": "Wants", "category": "Dining Out",
        "date": datetime.now(IST).date().isoformat(), "note": "SECRET MERCHANT",
    }
    response = client.post("/api/user/data", headers=headers, json={
        "ledgerChanges": {"creates": [{"key": "synthetic-expense", "expense": expense}]},
    })
    assert response.status_code == 200


def test_free_chat_exact_wire_payload_and_local_ledger(
    client_and_db, free_settings, monkeypatch,
):
    outbound = []

    def fake_http(url, *, json, headers, timeout, follow_redirects):
        outbound.append(json)
        assert url.endswith("/gemini-3.5-flash-lite:generateContent")
        assert headers == {"x-goog-api-key": "synthetic-key"}
        assert 0 < timeout <= 2 and follow_redirects is False
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "candidates": [{"content": {"parts": [{"text": '"top_spending_category"'}]}}],
        })

    monkeypatch.setattr("backend.services.chat.gemini_http.httpx.post", fake_http)
    client, sessions = client_and_db
    headers = register(client, "free_chat_user")
    other = register(client, "another_free_chat_user")
    seed(client, headers, 1234)
    seed(client, other, 4321)
    message = {
        "message": "What's my biggest category this month? Private label: Hana's Picnic 2026-09-02",
        "conversation": [{"role": "user", "content": "Private history, store receipt ₹923"}],
    }
    assert client.post("/api/chat", headers=headers, json=message).status_code == 403
    receipt = grant(client, headers)
    assert receipt.startswith("f-")
    assert client.get("/api/user/data", headers=headers).json()["capabilities"]["chatFreeRouting"] is True
    message["consentReceipt"] = receipt
    assert client.post("/api/chat", headers=other, json=message).status_code == 403
    result = client.post("/api/chat", headers=headers, json=message)
    assert result.status_code == 200
    assert "₹1,234" in result.json()["reply"] and "₹4,321" not in result.json()["reply"]

    # A full-body assertion protects against accidentally attaching user text,
    # assistant history, exact dates, ledger identifiers or results in the future.
    assert outbound == [{
        "systemInstruction": {"parts": [{"text": (
            "Classify this generic MoneyWise task. Return its operation if supported, "
            "or clarify if the task is ambiguous. Return only the selected operation."
        )}]},
        "contents": [{"role": "user", "parts": [{"text": "top_spending_category"}]}],
        "generationConfig": {
            "maxOutputTokens": 128,
            "thinkingConfig": {"thinkingLevel": "LOW"},
            "responseMimeType": "application/json",
            "responseJsonSchema": {"type": "string", "enum": ["top_spending_category", "clarify"]},
        },
    }]
    # The free provider quota is used up, but subsequent local answers still work.
    assert client.post("/api/chat", headers=headers, json=message).json() == result.json()
    assert client.delete("/api/chat/consent", headers=headers).status_code == 200
    assert client.post("/api/chat", headers=headers, json=message).status_code == 403
    assert len(outbound) == 1
    with sessions() as db:
        assert db.query(ChatUsage).filter_by(kind=FREE_GEMINI_KIND, status="ok", cost_microusd=0).count() == 1


def test_old_consent_receipt_does_not_enable_free_mode(client_and_db, free_settings):
    client, sessions = client_and_db
    headers = register(client, "old_consent")
    old_receipt = "a" * 32
    with sessions() as db:
        db.add(ChatConsent(user_id=db.query(User.id).scalar(), receipt=old_receipt))
        db.commit()
    assert client.get("/api/user/data", headers=headers).json()["capabilities"]["chatConsentReceipt"] is None
    old_message = {"message": "Am I on track?", "consentReceipt": old_receipt}
    assert client.post("/api/chat", headers=headers, json=old_message).status_code == 403
    assert grant(client, headers) != old_receipt


def test_provider_failure_and_unknown_questions_stay_local(client_and_db, free_settings, monkeypatch):
    calls = []

    def unavailable(key, method, payload, timeout):
        calls.append(payload)
        raise ProviderError("Synthetic outage")

    monkeypatch.setattr(free_gemini, "gemini_post", unavailable)
    client, _ = client_and_db
    headers = register(client, "local_fallback")
    receipt = grant(client, headers)
    for question in ("What do I spend?", "What is the weather?", "Am I on track this month?"):
        answer = client.post("/api/chat", headers=headers, json={"message": question, "consentReceipt": receipt})
        assert answer.status_code == 200
    assert answer.json()["toolsUsed"] == ["budget"]
    assert len(calls) == 1


def test_free_router_requires_free_confirmation_and_rejects_arbitrary_text():
    settings = Settings(llm_provider="gemini_free", gemini_api_key="synthetic", embeddings_enabled=True)
    assert get_free_router(settings) is None
    settings.gemini_free_tier_confirmed = True
    assert isinstance(get_free_router(settings), FreeGeminiRouter)
    assert get_embedder(settings) is None
    settings.gemini_paid_service_confirmed = True
    assert get_free_router(settings) is None
    with pytest.raises(TypeError):
        FreeGeminiRouter("synthetic").should_clarify("raw question text", timeout=1)
