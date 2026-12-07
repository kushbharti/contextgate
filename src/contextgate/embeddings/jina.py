"""Get embeddings from Jina AI (free key)."""

import time

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict


class EmbeddingSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    jina_api_key: str = ""
    embedding_model: str = "jina-embeddings-v3"
    embedding_dim: int = 1024


settings = EmbeddingSettings()

URL = "https://api.jina.ai/v1/embeddings"
BATCH_SIZE = 32  # texts per request


def call_jina(texts, task):
    """Send up to BATCH_SIZE texts. Returns one vector per text."""
    if not settings.jina_api_key:
        raise RuntimeError("JINA_API_KEY is empty. Add it to .env")

    headers = {"Authorization": "Bearer " + settings.jina_api_key}
    body = {
        "model": settings.embedding_model,
        "task": task,
        "dimensions": settings.embedding_dim,
        "normalized": True,
        "embedding_type": "float",
        "input": texts,
    }

    response = None
    for attempt in range(4):
        response = httpx.post(URL, json=body, headers=headers, timeout=60)
        if response.status_code in (429, 500, 503):  # too many requests, wait
            time.sleep(10 * (attempt + 1))
            continue
        break

    if response.status_code != 200:
        raise RuntimeError("Jina error " + str(response.status_code) + ": " + response.text[:300])

    items = sorted(response.json()["data"], key=lambda item: item["index"])
    vectors = []
    for item in items:
        values = item["embedding"]
        if len(values) != settings.embedding_dim:
            raise RuntimeError(
                "Got " + str(len(values)) + " numbers, expected " + str(settings.embedding_dim)
            )
        vectors.append(values)
    return vectors


def embed_documents(texts):
    """Embed text that we store."""
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        vectors += call_jina(texts[start : start + BATCH_SIZE], "retrieval.passage")
    return vectors


def embed_query(text):
    """Embed a user question."""
    return call_jina([text], "retrieval.query")[0]