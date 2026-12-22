"""Learning lab: shows every stage of the hybrid search (app/rag/retriever.py) for one
question on your real data, so you can watch what each step does.

    question → embedding → keyword query
             → vector search (top 20) + keyword search (top 20)
             → RRF merge → reranker (0-100) → drop below the cutoff → best 6

Run from backend/:
    uv run python scripts/explore_search.py                          lists chats you can search
    uv run python scripts/explore_search.py <chat_id> "<question>"   explores one question

Read-only: it runs in a transaction that is rolled back, so nothing in the database changes.
The models load first (~15 s).
"""

import asyncio
import sys
import time
import uuid
from pathlib import Path

from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, text

# Let `python scripts/explore_search.py` import the app package from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.documents.models import EMBEDDING_DIMENSIONS  # noqa: E402
from app.rag import embeddings, retriever  # noqa: E402

# The same pieces as HYBRID_SEARCH_SQL in retriever.py, run one at a time so each result can
# be printed. If you change the retriever's SQL, change these too: the check at the end warns
# when the real retriever picks different chunks than this script.
KEYWORD_QUERY_SQL = text(
    """
    SELECT CAST(plainto_tsquery('english', :question) AS text) AS all_words,
           replace(CAST(plainto_tsquery('english', :question) AS text), '&', '|') AS any_word
    """
)
VECTOR_HITS_SQL = text(
    """
    SELECT c.id, c.embedding <=> :embedding AS distance
    FROM document_chunks c JOIN documents d ON d.id = c.document_id
    WHERE d.chat_id = :chat_id AND d.status = 'ready'
    ORDER BY distance
    LIMIT :limit
    """
).bindparams(bindparam("embedding", type_=Vector(EMBEDDING_DIMENSIONS)))
KEYWORD_HITS_SQL = text(
    """
    WITH question AS (
        SELECT CAST(:query AS tsquery) AS query,
               tsvector_to_array(to_tsvector('english', :question)) AS words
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
    scored AS (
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
    )
    SELECT id, score FROM scored ORDER BY score DESC, id LIMIT :limit
    """
)
CHUNK_DETAILS_SQL = text(
    """
    SELECT c.id, c.content, c.heading, c.page_number, d.filename
    FROM document_chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY(:ids)
    """
)
SEARCHABLE_CHATS_SQL = text(
    """
    SELECT c.id, c.title, count(DISTINCT d.id) AS documents, count(ch.id) AS chunks
    FROM chats c
    JOIN documents d ON d.chat_id = c.id AND d.status = 'ready'
    JOIN document_chunks ch ON ch.document_id = d.id
    GROUP BY c.id
    ORDER BY max(c.updated_at) DESC
    """
)

RRF_K = 60  # the 60 in 1 / (60 + rank), as in retriever.py


def short(value: str, width: int) -> str:
    """One line, cut to `width` characters, so every table row fits on the screen."""
    value = " ".join(value.split())
    return value if len(value) <= width else value[: width - 1] + "…"


async def list_searchable_chats() -> None:
    async with SessionLocal() as db:
        chats = (await db.execute(SEARCHABLE_CHATS_SQL)).all()
    await engine.dispose()
    if not chats:
        print("No chat has a ready document yet. Upload one in the app first.")
        return
    print("Chats with ready documents (newest first):\n")
    for chat in chats:
        print(f"  {chat.id}  {short(chat.title, 40):40}  {chat.documents} docs, {chat.chunks} chunks")
    print('\nThen run:  uv run python scripts/explore_search.py <chat_id> "<question>"')


async def explore_search(chat_id: uuid.UUID, question: str) -> None:
    print(f'Question: "{question}"\n')
    async with SessionLocal() as db:
        # ---------- 0. Embedding: the question as 768 numbers (its "meaning") ----------
        started = time.perf_counter()
        retriever.get_reranker()  # load both models now, so the timings below are fair
        embeddings.get_embedding_model()
        load_time = time.perf_counter() - started

        started = time.perf_counter()
        query_vector = await asyncio.to_thread(embeddings.embed_question, question)
        embed_time = time.perf_counter() - started
        print("0. EMBEDDING")
        print(f"   {len(query_vector)} numbers, the first 5: {[round(x, 3) for x in query_vector[:5]]}")
        print(f'   (made from: "{embeddings.QUERY_INSTRUCTION}{question}")\n')

        # ---------- 1. Keyword query: stopwords dropped, words stemmed ----------
        started = time.perf_counter()
        all_words, any_word = (await db.execute(KEYWORD_QUERY_SQL, {"question": question})).one()
        print("1. KEYWORD QUERY  (plainto_tsquery with the 'english' config)")
        print(f"   all words must match : {all_words or '(no words left)'}")
        print(f"   any word may match   : {any_word or '(no words left)'}   ← what we search with\n")

        # ---------- 2 + 3. The two searches, 20 candidates each ----------
        await db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
        params = {"chat_id": chat_id, "limit": retriever.CANDIDATES_PER_SEARCH}
        vector_rows = (await db.execute(VECTOR_HITS_SQL, {**params, "embedding": query_vector})).all()
        keyword_rows = (
            (await db.execute(KEYWORD_HITS_SQL, {**params, "query": any_word, "question": question})).all()
            if any_word
            else []
        )
        vector_rank = {row.id: rank for rank, row in enumerate(vector_rows, start=1)}
        keyword_rank = {row.id: rank for rank, row in enumerate(keyword_rows, start=1)}
        candidate_ids = list(dict.fromkeys([*vector_rank, *keyword_rank]))  # both lists, no repeats
        chunks = {row.id: row for row in (await db.execute(CHUNK_DETAILS_SQL, {"ids": candidate_ids})).all()}
        sql_time = time.perf_counter() - started
        if not candidate_ids:
            print("No chunks found. Is this chat id right, and does it have a ready document?")
            return

        def where(chunk_id: uuid.UUID) -> str:
            chunk = chunks[chunk_id]
            page = f" p.{chunk.page_number}" if chunk.page_number else ""
            return short(f"{chunk.filename}{page}", 28)

        print("2. VECTOR SEARCH  (closest in meaning; distance 0 = same direction, 2 = opposite)")
        print(f"   {'rank':>4}  {'distance':>8}  {'where':28}  text")
        for rank, row in enumerate(vector_rows, start=1):
            text_start = short(chunks[row.id].content, 60)
            print(f"   {rank:>4}  {row.distance:>8.4f}  {where(row.id):28}  {text_start}")

        print(
            "\n3. KEYWORD SEARCH  (BM25: rare words count more, repeats help less each time,"
            " long chunks are not favoured)"
        )
        if not keyword_rows:
            print("   no chunk contains any of the words")
        else:
            print(f"   {'rank':>4}  {'score':>8}  {'where':28}  text")
            for rank, row in enumerate(keyword_rows, start=1):
                text_start = short(chunks[row.id].content, 60)
                print(f"   {rank:>4}  {row.score:>8.4f}  {where(row.id):28}  {text_start}")

        # ---------- 4. RRF: merge the two lists using positions only ----------
        fused = []
        for chunk_id in candidate_ids:
            ranks = [rank for rank in (vector_rank.get(chunk_id), keyword_rank.get(chunk_id)) if rank]
            score = sum(1 / (RRF_K + rank) for rank in ranks)
            fused.append((score, chunk_id, ranks))
        fused.sort(key=lambda item: (-item[0], item[1]))  # same order as the SQL: score, then id

        print(f"\n4. RRF MERGE  ({len(fused)} candidates; each list gives 1/({RRF_K} + rank), summed)")
        print(f"   {'#':>3}  {'found by':12}  {'sum':24}  {'where':28}  text")
        for position, (score, chunk_id, ranks) in enumerate(fused, start=1):
            found_by = (
                "both"
                if chunk_id in vector_rank and chunk_id in keyword_rank
                else "vector only"
                if chunk_id in vector_rank
                else "keyword only"
            )
            formula = f"{' + '.join(f'1/{RRF_K + rank}' for rank in ranks)} = {score:.4f}"
            print(
                f"   {position:>3}  {found_by:12}  {formula:24}  {where(chunk_id):28}  "
                f"{short(chunks[chunk_id].content, 40)}"
            )

        # ---------- 5. Reranker: reads question + chunk together, scores each pair ----------
        started = time.perf_counter()
        fused_ids = [chunk_id for _score, chunk_id, _ranks in fused]
        pairs = [
            (question, f"{chunk.heading}\n{chunk.content}" if chunk.heading else chunk.content)
            for chunk in (chunks[chunk_id] for chunk_id in fused_ids)
        ]
        raw_scores = await asyncio.to_thread(retriever.get_reranker().predict, pairs, batch_size=16)
        rerank_time = time.perf_counter() - started
        reranked = sorted(
            ((float(raw), chunk_id) for raw, chunk_id in zip(raw_scores, fused_ids, strict=True)),
            key=lambda pair: pair[0],
            reverse=True,
        )
        min_score = get_settings().reranker_min_score
        kept_ids = [chunk_id for raw, chunk_id in reranked if retriever.to_relevance(raw) >= min_score][
            : retriever.TOP_K
        ]

        print(
            f"\n5. RERANKER  (raw score: any number, higher = more relevant; shown 0-100 too.\n"
            f"   ✓ = kept: score >= {min_score:g} and among the best {retriever.TOP_K}; "
            f"✗ = dropped as not relevant)"
        )
        print(f"   {'final':>5}  {'raw':>7}  {'0-100':>6}  {'was RRF #':>9}     {'where':28}  text")
        for final, (raw, chunk_id) in enumerate(reranked, start=1):
            relevance = retriever.to_relevance(raw)
            mark = "✓" if chunk_id in kept_ids else ("✗" if relevance < min_score else " ")
            was = fused_ids.index(chunk_id) + 1
            print(
                f"   {final:>5}  {raw:>7.2f}  {relevance:>6.1f}  {was:>9}  {mark}  {where(chunk_id):28}  "
                f"{short(chunks[chunk_id].content, 50)}"
            )

        # ---------- Check: does the real retriever agree with this script? ----------
        real = await retriever.find_relevant_chunks(db, chat_id, question)
        real_ids = [chunk["id"] for chunk in real]
        script_ids = kept_ids
        print()
        if real_ids == script_ids:
            print(f"CHECK: the real retriever returns the same {len(real_ids)} chunks in the same order ✓")
        else:
            print("CHECK: WARNING, the real retriever returns different chunks than this script.")
            print("       Did retriever.py change? Update the SQL at the top of this script to match.")

        print(
            f"\nTIME: models loaded in {load_time:.1f} s (once, at startup in the app). Per question: "
            f"embedding {embed_time:.2f} s, SQL {sql_time:.2f} s, reranker {rerank_time:.2f} s"
        )
        await db.rollback()  # read-only, but make it explicit: nothing is ever saved
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) == 1:
        asyncio.run(list_searchable_chats())
    elif len(sys.argv) == 3:
        try:
            chat = uuid.UUID(sys.argv[1])
        except ValueError:
            sys.exit(f"Not a chat id: {sys.argv[1]}  (run without arguments to list chats)")
        asyncio.run(explore_search(chat, sys.argv[2]))
    else:
        sys.exit('Usage: uv run python scripts/explore_search.py [<chat_id> "<question>"]')
