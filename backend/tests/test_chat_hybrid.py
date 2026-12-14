"""Exercise both model transports with the same synthetic questions."""

import json

import httpx
import pytest

from backend.database import get_settings
from backend.services.chat.llm import hybrid
from backend.tests.test_chat_sql import ledger
from backend.tests.test_chat_text_gemini import chat, grant
from backend.tests.test_phase2_auth_sync import client_and_db

VARIATIONS = (
    "Add up my outflows today",
    "aaj ke debits mila ke kitne hue?",
    "total mony that went out so far today plz",
    "And today, how much left my account?",
)


def configure(monkeypatch, *, hosted):
    for key, value in {
        "LLM_PROVIDER": "hybrid", "CHAT_SKILLS_ENABLED": "true", "CHAT_SQL_ENABLED": "true",
        "CHAT_TEXT_ALLOWLIST": "sammie_b", "GROQ_API_KEY": "synthetic-groq",
        "OLLAMA_BASE_URL": "https://ollama.example.invalid" if hosted else "http://127.0.0.1:11434",
        "OLLAMA_API_TOKEN": "synthetic-proxy" if hosted else "",
        "VERCEL": "1" if hosted else "",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()


def payload_for(query="SELECT SUM(amount_inr) FROM my_transactions WHERE direction='debit'"):
    return json.dumps({"route": "sql", "sql": query, "slots": {}, "skill": None, "confidence": 0.95,
                       "clarification_question": None})


def response(url, content):
    message = {"content": content}
    body = {"message": message} if url.endswith("/api/chat") else {"choices": [{"message": message}]}
    return httpx.Response(200, request=httpx.Request("POST", url), json=body)


@pytest.mark.parametrize("hosted", [False, True])
@pytest.mark.parametrize("question", VARIATIONS)
def test_same_variations_through_both_transports(ledger, monkeypatch, hosted, question):
    client, _, owner, _ = ledger
    configure(monkeypatch, hosted=hosted)
    receipt = grant(client, owner, "hybrid_cloud")
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        body = kwargs["json"]
        wire = body["messages"][-1]["content"]
        assert question in wire
        assert not any(value in wire for value in (
            receipt, "RAW_SMS_FIXTURE_SECRET", "123456", "synthetic-groq", "synthetic-proxy",
        ))
        if hosted:
            schema = body["response_format"]["json_schema"]["schema"]
            assert set(schema["properties"]["slots"]["required"]) == set(schema["properties"]["slots"]["properties"])
        else:
            assert body["format"]["properties"]["route"]["type"] == "string"
        return response(url, payload_for())

    monkeypatch.setattr(hybrid.httpx, "post", post)
    try:
        result = chat(client, owner, receipt, question).json()
        assert result["toolsUsed"] == ["sql"]
        assert result["sqlProvider"] == ("groq" if hosted else "ollama")
        assert "₹1,119" in result["reply"]
        assert len(calls) == 1
        assert ("api.groq.com" in calls[0]) == hosted
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("hosted", [False, True])
@pytest.mark.parametrize("failure", ["quota", "invalid_sql", "timeout", "both_down"])
def test_failover_order_and_local_fallback(ledger, monkeypatch, hosted, failure):
    client, _, owner, _ = ledger
    configure(monkeypatch, hosted=hosted)
    receipt = grant(client, owner, "hybrid_cloud")
    calls = []

    def post(url, **_kwargs):
        calls.append(url)
        if failure == "both_down" or len(calls) == 1:
            if failure == "invalid_sql":
                return response(url, payload_for("SELECT * FROM users"))
            if failure in {"timeout", "both_down"}:
                raise httpx.ReadTimeout("mock")
            return httpx.Response(429, request=httpx.Request("POST", url))
        return response(url, payload_for())

    monkeypatch.setattr(hybrid.httpx, "post", post)
    try:
        result = chat(client, owner, receipt, "How much did I spend today?").json()
        assert result["toolsUsed"] == (["spending"] if failure == "both_down" else ["sql"])
        assert result.get("sqlProvider") == (None if failure == "both_down" else "ollama" if hosted else "groq")
        assert len(calls) == 2
        assert [("api.groq.com" in url) for url in calls] == [hosted, not hosted]
    finally:
        get_settings.cache_clear()


def test_hosted_ollama_requires_authenticated_https():
    from backend.database import Settings

    settings = Settings(_env_file=None, ollama_base_url="http://ollama.example.invalid",
                        ollama_api_token="unused", groq_api_key="")
    assert not hybrid.provider_order(settings, "hybrid_cloud")


def test_question_about_payments_made_is_read_only():
    from backend.services.chat.category_matching import looks_like_edit

    assert not looks_like_edit("how many outgoing payments did i make today")
    assert looks_like_edit("make my latest payment wants")


def test_enabling_cloud_requires_new_consent(ledger, monkeypatch):
    client, _, owner, _ = ledger
    configure(monkeypatch, hosted=False)
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    local_receipt = grant(client, owner, "hybrid_local")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-groq")
    get_settings.cache_clear()
    try:
        assert chat(client, owner, local_receipt, "Add up today's outflows").status_code == 403
        assert grant(client, owner, "hybrid_cloud") != local_receipt
    finally:
        get_settings.cache_clear()
