"""Shared, bounded transport for the Gemini Developer API."""

import httpx

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"


class ProviderError(Exception):
    """Service failure with no provider response body or credentials."""


class ProviderBusy(ProviderError):
    """The provider has rejected a request because of a quota."""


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
    except (httpx.HTTPError, ValueError):
        raise ProviderError("Gemini is unavailable") from None
    if not isinstance(result, dict):
        raise ProviderError("Unexpected Gemini response")
    return result
