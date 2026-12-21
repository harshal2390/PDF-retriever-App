"""Hybrid search: finds the passages of one chat's documents that best answer a question
(D-010, D-024, D-025).

    question ─→ vector search: top 20 chunks by meaning (pgvector, cosine)  ─┐
             └→ keyword search: top 20 chunks by words (Postgres full-text) ─┴→ RRF merge
             → reranker re-scores every candidate → best 6

Why both searches: vectors find passages that say the same thing in other words; keywords
find exact names, codes and numbers that vectors blur. Reciprocal Rank Fusion merges the
two ranked lists using positions only (1 / (60 + rank), summed when a chunk is in both),
so the two kinds of scores never need to be compared.

Why a reranker: both searches compare the question and a chunk separately. A cross-encoder
reads the question and the chunk together, which judges relevance much better, but it is
too slow to run on every chunk. So it only re-scores the ~40 candidates.
"""

import asyncio
import logging
import time
import uuid
from functools import cache

from pgvector.sqlalchemy import Vector
from sentence_transformers import CrossEncoder
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents.models import EMBEDDING_DIMENSIONS
from app.rag import embeddings

logger = logging.getLogger("documind")

CANDIDATES_PER_SEARCH = 20
TOP_K = 6

# One query does both searches and the merge. Only chunks of this chat's `ready`
# documents are searched.
# Keyword search: plainto_tsquery turns the question into stemmed words without stopwords,
# joined by AND ('limit' & 'bert'). Replacing & with | lets a chunk match ANY of them;
# ts_rank_cd ranks chunks with more (and closer) matches first.
HYBRID_SEARCH_SQL = text(
    """
    WITH question AS (
        SELECT CAST(replace(CAST(plainto_tsquery('english', :question) AS text), '&', '|') AS tsquery)
            AS query
    ),
    vector_hits AS (
        SELECT id, row_number() OVER (ORDER BY distance) AS rank
        FROM (
            SELECT c.id, c.embedding <=> :embedding AS distance
            FROM document_chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.chat_id = :chat_id AND d.status = 'ready'
            ORDER BY distance
            LIMIT :limit
        ) AS nearest
    ),
    keyword_hits AS (
        SELECT id, row_number() OVER (ORDER BY score DESC, id) AS rank
        FROM (
            SELECT c.id, ts_rank_cd(c.search_vector, question.query) AS score
            FROM document_chunks c JOIN documents d ON d.id = c.document_id, question
            WHERE d.chat_id = :chat_id AND d.status = 'ready' AND c.search_vector @@ question.query
            ORDER BY score DESC, c.id
            LIMIT :limit
        ) AS matches
    ),
    fused AS (
        SELECT id, sum(1.0 / (60 + rank)) AS score
        FROM (SELECT id, rank FROM vector_hits UNION ALL SELECT id, rank FROM keyword_hits) AS hits
        GROUP BY id
    )
    SELECT c.id, c.document_id, c.content, c.heading, c.page_number, d.filename, d.file_type
    FROM fused JOIN document_chunks c ON c.id = fused.id JOIN documents d ON d.id = c.document_id
    ORDER BY fused.score DESC, c.id
    """
).bindparams(bindparam("embedding", type_=Vector(EMBEDDING_DIMENSIONS)))


@cache
def get_reranker() -> CrossEncoder:
    """Loaded once (at startup, see main.py). The first call downloads the model (~90 MB).
    Like the embeddings, it runs on the GPU when there is one, otherwise the CPU (D-023)."""
    return CrossEncoder(get_settings().reranker_model)


async def find_relevant_chunks(db: AsyncSession, chat_id: uuid.UUID, question: str) -> list[dict]:
    """The best 6 passages for the question, best first. Each is a dict with id, document_id,
    content, heading, page_number, filename, file_type. Empty if nothing matches."""
    started = time.perf_counter()
    # The models are CPU/GPU-heavy, so they run in a thread and the server keeps serving others.
    query_vector = await asyncio.to_thread(embeddings.embed_question, question)

    # The HNSW index finds nearest chunks across ALL chats, and the chat filter is applied
    # after. Iterative scan makes pgvector keep searching until 20 chunks of this chat are
    # found, instead of stopping after its first batch (SET LOCAL: this transaction only).
    await db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    result = await db.execute(
        HYBRID_SEARCH_SQL,
        {"question": question, "embedding": query_vector, "chat_id": chat_id, "limit": CANDIDATES_PER_SEARCH},
    )
    candidates = [dict(row) for row in result.mappings()]
    if not candidates:
        return []

    # The heading is scored with the text: "Limitations" in the heading is strong evidence.
    pairs = [
        (question, f"{chunk['heading']}\n{chunk['content']}" if chunk["heading"] else chunk["content"])
        for chunk in candidates
    ]
    scores = await asyncio.to_thread(get_reranker().predict, pairs, batch_size=16)
    ranked = sorted(zip(scores, candidates, strict=True), key=lambda pair: pair[0], reverse=True)

    logger.info(
        "Search: %d candidates, best %d kept in %.2f s", len(candidates), TOP_K, time.perf_counter() - started
    )
    return [chunk for _score, chunk in ranked[:TOP_K]]
