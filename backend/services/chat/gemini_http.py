"""Shared, bounded transport for the Gemini Developer API."""

from typing import Literal

import httpx

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"
ErrorCategory = Literal["invalid_request", "auth", "quota", "timeout", "unavailable", "unreachable", "model_unavailable"]


class ProviderError(Exception):
    """Service failure with no provider response body or credentials."""

    def __init__(self, message: str, *, category: ErrorCategory = "unavailable"):
        super().__init__(message)
        self.category = category


class ProviderBusy(ProviderError):
    """The provider has rejected a request because of a quota."""

    def __init__(self, message: str):
        super().__init__(message, category="quota")


def gemini_post(key: str, method: str, payload: dict, timeout: float) -> dict:
    try:
        response = httpx.post(
            f"{GEMINI_ENDPOINT}/{method}", json=payload,
            headers={"x-goog-api-key": key}, timeout=timeout, follow_redirects=False,
        )
        if response.status_code == 429:
            raise ProviderBusy("Gemini quota reached")
        response.raise_for_status()
        result = response.json()
    except httpx.TimeoutException:
        raise ProviderError("Gemini timed out", category="timeout") from None
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        if status in (400, 404, 422):
            raise ProviderError("Gemini rejected the request", category="invalid_request") from None
        if status in (401, 403):
            raise ProviderError("Gemini authorization failed", category="auth") from None
        if status in (408, 504):
            raise ProviderError("Gemini timed out", category="timeout") from None
        raise ProviderError("Gemini is unavailable") from None
    except (httpx.HTTPError, ValueError):
        raise ProviderError("Gemini is unavailable") from None
    if not isinstance(result, dict):
        raise ProviderError("Unexpected Gemini response")
    return result
