"""Synthetic-only tests for the Stage 2 access, quotas, and Gemini adapters."""

import pytest

from backend.database import Settings, get_settings
from backend.models import ChatUsage, User
from backend.security import ApiError
from backend.services.chat import embeddings, gemini_http
from backend.services.chat.llm import gemini
from backend.services.chat.llm.factory import get_provider
from backend.services.chat.usage import BUSY_MESSAGE, reserve_slot
from backend.tests.test_chat import register
from backend.tests.test_phase2_auth_sync import client_and_db


@pytest.fixture()
def gemini_settings(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    monkeypatch.setenv("CHAT_PUBLIC_ENABLED", "true")
    monkeypatch.setenv("GEMINI_PAID_SERVICE_CONFIRMED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_public_chat_requires_consent_and_sends_only_redacted_question(
    client_and_db, gemini_settings, monkeypatch,
):
    calls = []

    def fake_post(key, method, payload, timeout):
        calls.append((method, payload, timeout))
        assert key == "synthetic-key"
        return {
            "candidates": [{"content": {"parts": [{"functionCall": {"name": "spending", "args": {}}}]}}],
            "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 20, "thoughtsTokenCount": 10},
        }

    monkeypatch.setattr(gemini, "gemini_post", fake_post)
    client, sessions = client_and_db
    headers = register(client, "public_chat")
    other = register(client, "another_account")
    message = {"message": "Show spending. My account 1234567890 and test@example.test"}
    assert client.get("/api/user/data", headers=headers).json()["capabilities"] == {
        "chat": True, "chatConsentReceipt": None, "chatFreeRouting": False, "chatTextMode": "",
    }
    assert client.post("/api/chat", headers=headers, json=message).status_code == 403
    assert client.put("/api/chat/consent", headers=headers, json={"adult": False, "accepted": True}).status_code == 400
    assert not calls

    receipt = client.put("/api/chat/consent", headers=headers, json={"adult": True, "accepted": True}).json()["receipt"]
    message["consentReceipt"] = receipt
    assert client.post("/api/chat", headers=other, json=message).status_code == 403
    reply = client.post("/api/chat", headers=headers, json=message)
    assert reply.status_code == 200
    assert reply.json()["toolsUsed"] == ["spending"]
    assert len(calls) == 1
    method, outbound, timeout = calls[0]
    assert method == "gemini-3.5-flash-lite:generateContent" and 0 < timeout <= 10
    assert outbound["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "LOW"}
    assert outbound["contents"] == [{"role": "user", "parts": [{
        "text": "Show spending. My [private detail] and [private address]",
    }]}]
    assert "consentReceipt" not in str(outbound) and "public_chat" not in str(outbound)
    with sessions() as db:
        usage = db.query(ChatUsage).one()
        assert (usage.input_tokens, usage.output_tokens, usage.cost_microusd) == (300, 30, 165)
    assert client.delete("/api/chat/consent", headers=headers).status_code == 200
    assert client.post("/api/chat", headers=headers, json=message).status_code == 403
    new = client.put("/api/chat/consent", headers=headers, json={"adult": True, "accepted": True}).json()["receipt"]
    assert new != receipt
    assert client.post("/api/chat", headers=headers, json=message).status_code == 403
    assert len(calls) == 1


def test_provider_fails_closed_without_billing_attestation():
    settings = Settings(llm_provider="gemini", gemini_api_key="synthetic", gemini_paid_service_confirmed=False, embeddings_enabled=True)
    assert get_provider(settings) is None
    assert embeddings.get_embedder(settings) is None


def test_provider_quota_returns_busy_without_exposing_provider_content(
    client_and_db, gemini_settings, monkeypatch,
):
    import httpx

    def overloaded(url, *, json, headers, timeout, follow_redirects):
        assert "synthetic-key" not in url and headers["x-goog-api-key"] == "synthetic-key"
        return httpx.Response(429, json={"error": "sensitive synthetic provider details"})

    monkeypatch.setattr(gemini_http.httpx, "post", overloaded)
    client, sessions = client_and_db
    headers = register(client, "overloaded_provider")
    receipt = client.put("/api/chat/consent", headers=headers, json={"adult": True, "accepted": True}).json()["receipt"]
    reply = client.post("/api/chat", headers=headers, json={"message": "Show spending", "consentReceipt": receipt})
    assert reply.status_code == 429 and reply.json() == {"error": BUSY_MESSAGE}
    with sessions() as db:
        usage = db.query(ChatUsage).one()
        assert usage.status == "failed" and usage.cost_microusd == gemini.MAX_CHAT_COST


def test_embedding_toggle_and_payload(monkeypatch):
    calls = []

    def fake_post(key, method, payload, timeout):
        calls.append((method, payload))
        return {"embeddings": [{"values": [0.5] * 1536}]}

    monkeypatch.setattr(embeddings, "gemini_post", fake_post)
    config = Settings(llm_provider="gemini", gemini_api_key="synthetic", gemini_paid_service_confirmed=True)
    assert embeddings.get_embedder(config) is None
    config.embeddings_enabled = True
    embedder = embeddings.get_embedder(config)
    assert len(embedder.embed(["Groceries at Example Store, account 1234567890"], 1)[0]) == 1536
    method, payload = calls[0]
    assert method == "gemini-embedding-2:batchEmbedContents"
    assert payload == {"requests": [{
        "model": "models/gemini-embedding-2", "outputDimensionality": 1536,
        "content": {"parts": [{"text": "title: none | text: Groceries at Example Store, [private detail] "}]},
    }]}
    assert embeddings.FakeEmbedder().embed(["Cafe"], 1) == embeddings.FakeEmbedder().embed(["Cafe"], 1)


def test_cost_reservations_block_chat_and_embedding_before_provider_work(client_and_db, gemini_settings):
    client, sessions = client_and_db
    headers = register(client, "budget_test")
    receipt = client.put("/api/chat/consent", headers=headers, json={"adult": True, "accepted": True}).json()["receipt"]
    settings = Settings(
        chat_daily_cost_microusd=10, embedding_daily_cost_microusd=8, ai_monthly_cost_microusd=15,
    )
    with sessions() as db:
        user_id = db.query(User.id).scalar()
        reserve_slot(db, user_id, settings, cost=8, receipt=receipt)
        with pytest.raises(ApiError) as error:
            reserve_slot(db, user_id, settings, cost=3, receipt=receipt)
        assert error.value.status_code == 429 and error.value.message == BUSY_MESSAGE
        reserve_slot(db, user_id, settings, cost=7, kind="embedding", receipt=receipt)
        with pytest.raises(ApiError) as error:
            reserve_slot(db, user_id, settings, cost=1, kind="embedding", receipt=receipt)
        assert error.value.status_code == 429
        assert db.query(ChatUsage).count() == 2
