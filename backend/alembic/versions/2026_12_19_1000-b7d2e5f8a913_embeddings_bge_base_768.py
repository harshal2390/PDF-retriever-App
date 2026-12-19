"""Embedding model changed to bge-base-en-v1.5: vectors go from 1024 to 768 numbers (D-022).

Vectors from one model can't be converted to another model's vectors, so existing
chunks are deleted and their documents are marked failed with a message asking for a
new upload. The HNSW index is tied to the column type, so it is dropped and rebuilt.

Revision ID: b7d2e5f8a913
Revises: a1f3c9d2e4b7
Create Date: 2026-12-19 10:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7d2e5f8a913"
down_revision: str | Sequence[str] | None = "a1f3c9d2e4b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def change_dimensions(dimensions: int) -> None:
    op.execute("DELETE FROM document_chunks")
    op.execute(
        "UPDATE documents SET status = 'failed', chunk_count = 0, "
        "error_message = 'The search model was updated. Please upload this file again.' "
        "WHERE status IN ('ready', 'processing')"
    )
    op.drop_index("ix_document_chunks_embedding", table_name="document_chunks")
    op.execute(f"ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector({dimensions})")
    op.create_index(
        "ix_document_chunks_embedding",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def upgrade() -> None:
    change_dimensions(768)


def downgrade() -> None:
    change_dimensions(1024)
