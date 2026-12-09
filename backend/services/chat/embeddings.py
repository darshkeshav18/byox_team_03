"""Swappable text embeddings. Retrieval is wired in a later stage."""

import hashlib
from math import isfinite
from typing import Protocol

from backend.database import GEMINI_EMBEDDING_MODEL_DEFAULT, Settings
from backend.services.chat.chat_logic import redact
from backend.services.chat.gemini_http import ProviderError, gemini_post

EMBEDDING_MODEL = GEMINI_EMBEDDING_MODEL_DEFAULT
DIMENSIONS = 1536
EMBEDDING_BATCH_SIZE = 50
EMBEDDING_BATCH_INPUT = 8000


class Embedder(Protocol):
    def embed(self, documents: list[str], timeout: float, *, query: bool = False) -> list[list[float]]: ...


class FakeEmbedder:
    def embed(self, documents: list[str], timeout: float, *, query: bool = False) -> list[list[float]]:
        return [
            [(byte - 127.5) / 127.5 for byte in hashlib.shake_256(text.encode()).digest(DIMENSIONS)]
            for text in documents
        ]


def embedding_requests(documents: list[str], *, query: bool, model: str = EMBEDDING_MODEL) -> list[dict]:
    if len(documents) > EMBEDDING_BATCH_SIZE:
        raise ProviderError("Embedding batch exceeds its document limit")
    prefix = "task: search result | query: " if query else "title: none | text: "
    texts = [prefix + redact(document) for document in documents]
    if sum(len(value.encode()) for value in texts) > EMBEDDING_BATCH_INPUT:
        raise ProviderError("Embedding batch exceeds its input budget")
    return [
        {"model": f"models/{model}", "outputDimensionality": DIMENSIONS,
         "content": {"parts": [{"text": value}]}}
        for value in texts
    ]


class GeminiEmbedder:
    def __init__(self, key: str, model: str = EMBEDDING_MODEL):
        self._key = key
        self._model = model

    def embed(self, documents: list[str], timeout: float, *, query: bool = False) -> list[list[float]]:
        requests = embedding_requests(documents, query=query, model=self._model)
        if not requests:
            return []
        result = gemini_post(self._key, f"{self._model}:batchEmbedContents", {"requests": requests}, timeout)
        try:
            vectors = [entry["values"] for entry in result["embeddings"]]
            if len(vectors) != len(requests) or any(
                len(vector) != DIMENSIONS or not all(isfinite(value) for value in vector)
                for vector in vectors
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Unexpected Gemini embedding result") from None
        return vectors


def get_embedder(settings: Settings) -> Embedder | None:
    if not settings.embeddings_enabled:
        return None
    provider = settings.llm_provider.strip().lower()
    if provider == "fake":
        return FakeEmbedder()
    key = settings.gemini_api_key.get_secret_value().strip()
    if provider == "gemini" and settings.gemini_paid_service_confirmed and key:
        return GeminiEmbedder(key, settings.gemini_embedding_model)
    return None
