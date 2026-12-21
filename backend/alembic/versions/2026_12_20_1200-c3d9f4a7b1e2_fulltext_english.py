"""Keyword search uses the `english` full-text config instead of `simple` (D-024).

`english` drops stopwords ("what", "are", "the") and reduces words to their stem
("limitations" → "limit"), so keyword search finds the words that matter. Only the
generated column's expression changes: Postgres recomputes it for every chunk and
rebuilds the GIN index. Embeddings are untouched, so nothing needs re-uploading.

Revision ID: c3d9f4a7b1e2
Revises: b7d2e5f8a913
Create Date: 2026-12-20 12:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c3d9f4a7b1e2"
down_revision: str | Sequence[str] | None = "b7d2e5f8a913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE document_chunks ALTER COLUMN search_vector "
        "SET EXPRESSION AS (to_tsvector('english', content))"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE document_chunks ALTER COLUMN search_vector "
        "SET EXPRESSION AS (to_tsvector('simple', content))"
    )
