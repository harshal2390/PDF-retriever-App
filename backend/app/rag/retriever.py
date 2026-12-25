"""Hybrid search: finds the passages of one chat's documents that best answer a question
(D-010, D-024, D-025, D-028, D-034).

    question ─→ vector search: top 20 chunks by meaning (pgvector, cosine)  ─┐
             └→ keyword search: top 20 chunks by words (BM25)              ─┴→ RRF merge
             → reranker scores every candidate 0-100 → the best 3, and up to 6 if they score enough

Why both searches: vectors find passages that say the same thing in other words; keywords
find exact names, codes and numbers that vectors blur. Reciprocal Rank Fusion merges the
two ranked lists using positions only (1 / (60 + rank), summed when a chunk is in both),
so the two kinds of scores never need to be compared.

Why a reranker: both searches compare the question and a chunk separately. A cross-encoder
reads the question and the chunk together, which judges relevance much better, but it is
too slow to run on every chunk. So it only re-scores the ~40 candidates.

Its order is good, but its scores are not: a right passage can come first with 0.2 out of 100
when the question uses other words, has typos or needs two passages. So the best 3 are always
sent, and the score only decides about the 4th to 6th. For a question the documents don't
answer, these 3 are unrelated, and the prompt tells the model to say that the answer is missing.
"""

import asyncio
import logging
import math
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
ALWAYS_KEPT = 3  # sent whatever their score (D-034)

# One query does both searches and the merge. Only chunks of this chat's `ready`
# documents are searched.
# Keyword search (D-028): the question becomes stemmed words without stopwords ("What are the
# limitations of BERT?" → limit, bert), the same way each chunk's search_vector was made. A
# chunk matches if it has ANY of them (plainto_tsquery joins them with &, replaced by |).
# Matches are ranked with BM25, the standard keyword ranking: a rare word ("truncate")
# counts more than a common one ("table"), repeating a word helps less each time, and long
# chunks don't win just by having more words. Postgres has no built-in BM25, so the formula
# is written out below; the counts come from the search_vector column.
HYBRID_SEARCH_SQL = text(
    """
    WITH question AS (
        SELECT CAST(replace(CAST(plainto_tsquery('english', :question) AS text), '&', '|') AS tsquery)
                   AS query,
               tsvector_to_array(to_tsvector('english', :question)) AS words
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
    -- BM25 needs the whole chat: how many chunks it has and how long they are on average.
    -- A chunk's length is its number of different words (stopwords already removed).
    collection AS (
        SELECT count(*) AS chunk_count, avg(length(c.search_vector)) AS average_length
        FROM document_chunks c JOIN documents d ON d.id = c.document_id
        WHERE d.chat_id = :chat_id AND d.status = 'ready'
    ),
    -- One row per (matching chunk, question word it contains), with how often it contains it.
    word_hits AS (
        SELECT c.id, length(c.search_vector) AS chunk_length, word.lexeme AS word,
               array_length(word.positions, 1) AS times_in_chunk
        FROM document_chunks c JOIN documents d ON d.id = c.document_id, question,
             unnest(c.search_vector) AS word
        WHERE d.chat_id = :chat_id AND d.status = 'ready' AND c.search_vector @@ question.query
          AND word.lexeme = ANY (question.words)
    ),
    -- In how many chunks each question word appears: the fewer, the rarer, the more it counts.
    word_rarity AS (
        SELECT word, count(*) AS chunks_with_word FROM word_hits GROUP BY word
    ),
    keyword_hits AS (
        SELECT id, row_number() OVER (ORDER BY score DESC, id) AS rank
        FROM (
            SELECT h.id, sum(
                -- rarity (IDF): ln(1 + (chunks without the word + 0.5) / (chunks with it + 0.5))
                ln(1 + (s.chunk_count - r.chunks_with_word + 0.5) / (r.chunks_with_word + 0.5))
                -- frequency, with diminishing returns (k1 = 1.2) and adjusted for chunk length
                -- (b = 0.75: a long chunk needs more mentions for the same score)
                * h.times_in_chunk * (1.2 + 1)
                / (h.times_in_chunk + 1.2 * (1 - 0.75 + 0.75 * h.chunk_length / s.average_length))
            ) AS score
            FROM word_hits h JOIN word_rarity r USING (word), collection s
            GROUP BY h.id
            ORDER BY score DESC, h.id
            LIMIT :limit
        ) AS best
    ),
    fused AS (
        SELECT id, sum(1.0 / (60 + rank)) AS score
        FROM (SELECT id, rank FROM vector_hits UNION ALL SELECT id, rank FROM keyword_hits) AS hits
        GROUP BY id
    )
    -- Each search's own rank is returned too (NULL = not in that search's top 20), so
    -- scripts/eval_rag.py can score each search alone from this same query.
    SELECT c.id, c.document_id, c.content, c.heading, c.page_number, d.filename, d.file_type,
           v.rank AS vector_rank, k.rank AS keyword_rank
    FROM fused JOIN document_chunks c ON c.id = fused.id JOIN documents d ON d.id = c.document_id
         LEFT JOIN vector_hits v ON v.id = fused.id LEFT JOIN keyword_hits k ON k.id = fused.id
    ORDER BY fused.score DESC, c.id
    """
).bindparams(bindparam("embedding", type_=Vector(EMBEDDING_DIMENSIONS)))


@cache
def get_reranker() -> CrossEncoder:
    """Loaded once (at startup, see main.py). The first call downloads the model (~90 MB).
    Like the embeddings, it runs on the GPU when there is one, otherwise the CPU (D-023)."""
    return CrossEncoder(get_settings().reranker_model)


def to_relevance(raw_score: float) -> float:
    """The reranker's raw score (any number: high = relevant, very negative = unrelated) as
    0-100, using the sigmoid curve: 0 → 50, +2 → 88, -2 → 12. Easier to read and to set a
    cutoff on. Not a calibrated "percent sure": the model was trained to rank, not to measure."""
    return 100 / (1 + math.exp(-raw_score))


async def find_relevant_chunks(db: AsyncSession, chat_id: uuid.UUID, question: str) -> list[dict]:
    """The best (at most 6) relevant passages for the question, best first. Each is a dict
    with id, document_id, content, heading, page_number, filename, file_type (plus vector_rank
    and keyword_rank, used only by the eval script). Empty only if the chat has
    no searchable text."""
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
    raw_scores = await asyncio.to_thread(get_reranker().predict, pairs, batch_size=16)
    min_score = get_settings().reranker_min_score
    ranked = sorted(
        ((to_relevance(float(score)), chunk) for score, chunk in zip(raw_scores, candidates, strict=True)),
        key=lambda pair: pair[0],
        reverse=True,
    )
    kept = [
        chunk
        for position, (relevance, chunk) in enumerate(ranked[:TOP_K])
        if position < ALWAYS_KEPT or relevance >= min_score
    ]

    logger.info(
        "Search: %d candidates, %d kept (best %d, more if score >= %g) in %.2f s",
        len(candidates),
        len(kept),
        ALWAYS_KEPT,
        min_score,
        time.perf_counter() - started,
    )
    return kept
