"""Indexing: turns an uploaded file into searchable chunks. Runs in the background
after `POST /documents/{id}/complete` has answered 202 (D-007).

    file bytes → reader.py (headings, paragraphs, tables, pages → chunks of ≤ 400 tokens)
               → bge-base embeddings → document_chunks rows → status `ready`

Why these settings (see docs/decisions.md):
- Chunks follow the document's structure, so each keeps its page and heading for
  citations. At most 400 tokens, so the question + chunk still fit the reranker's
  512-token limit.
- No overlap: cuts fall at natural boundaries, and each chunk is embedded with its
  headings in front, one per line ("Termination\nNotice\n..."), which gives it context.
  The stored `heading` column joins them with " > " instead, for display.

Reading and embedding keep the CPU busy, so they run in a worker thread, one document at a
time: the API stays responsive, and two big uploads don't fight for the CPU and memory.
If anything fails, the document becomes `failed` with a readable reason.
"""

import asyncio
import logging
import threading
import uuid

from sqlalchemy import update

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.documents.models import Document, DocumentChunk
from app.documents.reader import read_file
from app.rag import embeddings

logger = logging.getLogger("documind")

# One document at a time through the reader + the embedding model.
indexing_lock = threading.Lock()


def extract_chunks(file_bytes: bytes, file_type: str) -> tuple[int | None, list[dict]]:
    """Read, chunk and embed one file (blocking; runs in a thread).
    Returns (page count for PDFs, chunk rows ready to insert)."""
    with indexing_lock:
        settings = get_settings()
        max_pages = settings.max_pdf_pages
        page_count, chunks = read_file(file_bytes, file_type, max_pages)
        if not chunks:
            raise AppError(422, "No text found. Scanned files and images aren't supported.")
        # Checked before embedding, so an over-long file fails fast instead of after minutes.
        if len(chunks) > settings.max_chunks_per_document:
            raise AppError(422, f"This document is too long (about {max_pages} pages at most).")

        # What gets embedded: headings + text. What gets stored and shown: the text.
        texts = []
        for chunk in chunks:
            headings = chunk["heading"].split(" > ") if chunk["heading"] else []
            texts.append("\n".join([*headings, chunk["content"]]))
        vectors = embeddings.embed_documents(texts)
        rows = [{**chunk, "embedding": vector} for chunk, vector in zip(chunks, vectors, strict=True)]
        return page_count, rows


async def index_document(document_id: uuid.UUID, file_bytes: bytes, session_maker=SessionLocal) -> None:
    """Background job. Opens its own database sessions, because the request's session is
    closed by the time this runs. `session_maker` is replaceable so tests can run it
    inside their rolled-back transaction."""
    try:
        async with session_maker() as db:
            document = await db.get(Document, document_id)
            if document is None:  # deleted before indexing started
                return
            file_type = document.file_type

        page_count, rows = await asyncio.to_thread(extract_chunks, file_bytes, file_type)

        # All chunks and the `ready` status in one commit: a document is never half-indexed.
        async with session_maker() as db:
            document = await db.get(Document, document_id)
            if document is None:  # deleted while indexing
                return
            db.add_all(
                DocumentChunk(document_id=document_id, chunk_index=index, **row)
                for index, row in enumerate(rows)
            )
            document.status = "ready"
            document.error_message = None
            document.page_count = page_count
            document.chunk_count = len(rows)
            await db.commit()
        logger.info("Indexed document %s: %d chunks", document_id, len(rows))
    except Exception as exc:
        reason = exc.detail if isinstance(exc, AppError) else "Indexing failed. Please try uploading again."
        if not isinstance(exc, AppError):
            logger.exception("Indexing failed for document %s", document_id)
        async with session_maker() as db:
            await db.rollback()  # clear a failed commit, if that's what went wrong
            await db.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(status="failed", error_message=reason)
            )
            await db.commit()
