"""The `documents` and `document_chunks` tables.

A document is one uploaded file inside a chat (D-001). Indexing splits it into
chunks; each chunk stores its text, where it came from (page / heading) and two
search indexes:
- `embedding`: a vector of the chunk's meaning (pgvector, HNSW index) for vector search
- `search_vector`: its words (Postgres full-text, GIN index) for keyword search
Together they give hybrid search (D-010).
"""

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Computed, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin

# bge-base-en-v1.5 outputs 768 numbers per text (D-022). Changing the
# embedding model means a migration + re-embedding every chunk.
EMBEDDING_DIMENSIONS = 768


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("file_type IN ('pdf', 'docx', 'md', 'txt')", name="ck_documents_file_type"),
        CheckConstraint(
            "status IN ('pending_upload', 'processing', 'ready', 'failed')",
            name="ck_documents_status",
        ),
        Index("ix_documents_chat_id", "chat_id"),
        Index("ix_documents_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    chat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"))
    # Also stored here (not only via the chat) so "is this mine?" checks and the
    # dashboard counts are one simple query.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))  # original name, for display only
    file_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    # "{user_id}/{chat_id}/{document_id}.{ext}" in Supabase Storage. Built from ids,
    # never from the user's filename, so a name like "../../x" can't escape the folder.
    storage_path: Mapped[str] = mapped_column(String(500), unique=True)
    status: Mapped[str] = mapped_column(String(20), server_default="pending_upload")
    error_message: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)  # PDFs only
    chunk_count: Mapped[int] = mapped_column(Integer, server_default="0")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_document_id", "document_id"),
        # HNSW: an approximate nearest-neighbour index, so vector search stays fast
        # without comparing the question with every chunk. Cosine distance matches
        # how the embedding model is trained.
        Index(
            "ix_document_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # GIN: the standard index for full-text search.
        Index("ix_document_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    chunk_index: Mapped[int] = mapped_column(Integer)  # order inside the document
    content: Mapped[str] = mapped_column(Text)
    heading: Mapped[str | None] = mapped_column(Text)  # e.g. "Installation > Windows"
    page_number: Mapped[int | None] = mapped_column(Integer)  # PDFs only
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    # Filled by Postgres from `content` on every insert/update; code never writes it.
    # 'english' drops stopwords and stems words ("limitations" → "limit"), so a question
    # matches the words that matter (D-024).
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', content)", persisted=True)
    )
