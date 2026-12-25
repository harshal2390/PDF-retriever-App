"""The embedding model: turns text into a vector of 768 numbers that captures its meaning
(D-022). Similar meanings give vectors that point the same way, which is what vector
search compares (cosine distance in pgvector).

BAAI/bge-base-en-v1.5 runs on Cloudflare Workers AI (D-035), so this server needs no AI
libraries and little memory. `run_model` is the one place that calls Cloudflare; the
reranker (retriever.py) uses it too.

Chunks and questions are embedded differently on purpose: bge expects a short
instruction in front of a search question and plain text for passages.
"""

import asyncio
import logging
from functools import cache

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("documind")

EMBEDDING_MODEL = "@cf/baai/bge-base-en-v1.5"
MAX_TEXTS_PER_REQUEST = 100  # Cloudflare's limit
# bge's own instruction for search questions (from the model card). Passages get no instruction.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

DAILY_LIMIT_REACHED = 3036  # Cloudflare's error code: the free 10,000 neurons a day are used up


@cache
def get_cloudflare_client() -> httpx.AsyncClient:
    """One client, reused, so its connections are kept open between requests."""
    settings = get_settings()
    return httpx.AsyncClient(
        base_url=f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}/ai/run/",
        headers={"Authorization": f"Bearer {settings.cloudflare_api_token}"},
        timeout=30,
    )


async def run_model(model: str, body: dict) -> dict:
    """The model's result. A busy or unreachable Cloudflare gets one second try."""
    for attempt in (1, 2):
        try:
            response = await get_cloudflare_client().post(model, json=body)
        except httpx.TransportError as exc:
            problem, can_retry = repr(exc), True
        else:
            if response.is_success:
                return response.json()["result"]
            problem = f"HTTP {response.status_code}: {response.text[:300]}"
            if f'"code":{DAILY_LIMIT_REACHED}' in response.text.replace(" ", ""):
                logger.warning("Cloudflare's free daily limit is used up")
                raise AppError(429, "Today's free AI limit is used up. Please try again tomorrow.")
            can_retry = response.status_code in (408, 429) or response.status_code >= 500
        if not can_retry or attempt == 2:
            break
        await asyncio.sleep(1)
    logger.error("Cloudflare failed for %s: %s", model, problem)
    raise AppError(502, "The search service failed. Please try again in a minute.")


async def embed_documents(texts: list[str]) -> list[list[float]]:
    """Vectors for document chunks, in the same order."""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), MAX_TEXTS_PER_REQUEST):
        batch = texts[start : start + MAX_TEXTS_PER_REQUEST]
        # "cls" is how bge was trained; Cloudflare's default ("mean") gives other vectors.
        result = await run_model(EMBEDDING_MODEL, {"text": batch, "pooling": "cls"})
        vectors += result["data"]
    return vectors


async def embed_question(question: str) -> list[float]:
    """The vector of a search question."""
    return (await embed_documents([QUERY_INSTRUCTION + question]))[0]
