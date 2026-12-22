"""Indexing: turns an uploaded file into searchable chunks. Runs in the background
after `POST /documents/{id}/complete` has answered 202 (D-007).

    file bytes → Docling (structure: headings, paragraphs, tables, pages; OCR off)
               → HybridChunker (≤ 400 tokens per chunk, never across a section)
               → bge-base embeddings → document_chunks rows → status `ready`

Why these settings (see docs/decisions.md):
- Chunks follow the document's structure, so each keeps its page and heading for
  citations. Size is counted in tokens of the embedding model, at most 400, so the
  question + chunk still fit the reranker's 512-token limit (Slice 3).
- No overlap: cuts fall at natural boundaries, and each chunk is embedded with its
  headings in front, one per line ("Termination\nNotice\n..."), which gives it context.
  The stored `heading` column joins them with " > " instead, for display.

Docling and the embedding model are heavy (on the GPU when there is one, else the CPU,
D-023), so they run in a worker thread, one document at a time: the API stays
responsive, and two big uploads don't fight for the CPU or the GPU's 4 GB of memory.
If anything fails, the document becomes `failed` with a readable reason.
"""

import asyncio
import io
import logging
import threading
import uuid
from functools import cache

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.exceptions import ConversionError
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from docling_core.types.io import DocumentStream
from sqlalchemy import update

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.documents.models import Document, DocumentChunk
from app.rag import embeddings

logger = logging.getLogger("documind")

MAX_CHUNK_TOKENS = 400

# One document at a time through Docling + the embedding model.
indexing_lock = threading.Lock()


@cache
def get_document_pipeline() -> tuple[DocumentConverter, HybridChunker]:
    """Built once and reused. Docling loads its layout model on the first PDF, and runs its
    layout and table models on the GPU when one is available (its default device is `auto`)."""
    converter = DocumentConverter(
        # Docling reads .txt with its Markdown reader: plain text is valid Markdown.
        allowed_formats=[InputFormat.PDF, InputFormat.DOCX, InputFormat.MD],
        format_options={
            # OCR off: we read the PDF's text layer only. OCR is slow, and scanned files
            # are out of scope (D-008); they fail with "No text found".
            InputFormat.PDF: PdfFormatOption(pipeline_options=PdfPipelineOptions(do_ocr=False))
        },
    )
    tokenizer = HuggingFaceTokenizer.from_pretrained(
        embeddings.EMBEDDING_MODEL_NAME, max_tokens=MAX_CHUNK_TOKENS
    )
    # merge_peers: small neighbouring pieces under the same heading become one chunk.
    chunker = HybridChunker(tokenizer=tokenizer, merge_peers=True)
    return converter, chunker


def extract_chunks(file_bytes: bytes, file_type: str) -> tuple[int | None, list[dict]]:
    """Parse, chunk and embed one file (blocking; runs in a thread).
    Returns (page count for PDFs, chunk rows ready to insert)."""
    with indexing_lock:
        converter, chunker = get_document_pipeline()
        settings = get_settings()
        max_pages = settings.max_pdf_pages
        try:
            result = converter.convert(
                DocumentStream(name=f"upload.{file_type}", stream=io.BytesIO(file_bytes)),
                max_num_pages=max_pages,
            )
        except ConversionError as exc:
            if "max_num_pages" in str(exc):
                raise AppError(422, f"PDFs can have at most {max_pages} pages") from None
            raise AppError(422, "This file couldn't be read. It may be damaged.") from None

        document = result.document
        chunks = [chunk for chunk in chunker.chunk(document) if chunk.text.strip()]
        if not chunks:
            raise AppError(422, "No text found. Scanned files and images aren't supported.")
        # Checked before embedding, so an over-long file fails fast instead of after minutes.
        if len(chunks) > settings.max_chunks_per_document:
            raise AppError(422, f"This document is too long (about {max_pages} pages at most).")

        # What gets embedded: heading path + text. What gets stored and shown: the text.
        vectors = embeddings.embed_documents([chunker.contextualize(chunk) for chunk in chunks])

        rows = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            pages = [prov.page_no for item in chunk.meta.doc_items for prov in item.prov]
            rows.append(
                {
                    "content": chunk.text,
                    "heading": " > ".join(chunk.meta.headings) if chunk.meta.headings else None,
                    "page_number": min(pages) if pages else None,  # only PDFs have pages
                    "embedding": vector,
                }
            )
        page_count = len(document.pages) if file_type == "pdf" else None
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
