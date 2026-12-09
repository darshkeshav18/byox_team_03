import httpx
import pytest

from backend.services.chat.gemini_http import ProviderBusy, ProviderError, gemini_post


@pytest.mark.parametrize(("status", "category"), [
    (400, "invalid_request"), (404, "invalid_request"), (401, "auth"),
    (403, "auth"), (429, "quota"), (504, "timeout"), (503, "unavailable"),
])
def test_transport_categorizes_errors_without_provider_response(status, category, monkeypatch):
    def response(url, **kwargs):
        return httpx.Response(status, text="Sensitive provider error body", request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", response)
    with pytest.raises(ProviderError) as caught:
        gemini_post("synthetic-sensitive-key", "example", {"question": "Sensitive request"}, 2)
    assert caught.value.category == category
    assert isinstance(caught.value, ProviderBusy) == (status == 429)
    assert "Sensitive" not in str(caught.value) and "synthetic-sensitive-key" not in str(caught.value)


def test_transport_timeout_does_not_forward_exception_text(monkeypatch):
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("Sensitive timeout detail")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(ProviderError) as caught:
        gemini_post("synthetic", "example", {}, 2)
    assert caught.value.category == "timeout"
    assert "Sensitive" not in str(caught.value)


@pytest.mark.parametrize(("name", "rejected"), [
    ("GEMINI_CHAT_MODEL", "gemini-2.5-flash"),
    ("GEMINI_CHAT_MODEL", "unknown-model"),
    ("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2-preview"),
])
def test_settings_reject_unapproved_model_at_startup(monkeypatch, name, rejected):
    from pydantic import ValidationError
    from backend.database import Settings

    monkeypatch.setenv(name, rejected)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    assert name.lower() in str(error.value)
    assert rejected not in str(error.value)


def test_settings_accept_pinned_models(monkeypatch):
    from backend.database import Settings

    monkeypatch.setenv("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2")
    settings = Settings(_env_file=None)
    assert settings.gemini_chat_model == "gemini-3.5-flash-lite"
    assert settings.gemini_embedding_model == "gemini-embedding-2"
