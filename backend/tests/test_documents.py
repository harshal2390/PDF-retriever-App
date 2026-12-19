"""Documents: the two upload steps with every check, view link, delete, and indexing.

The browser's upload to Supabase is played by putting bytes into `fake_storage.files`.
Indexing tests run the real Docling + chunker on a small Markdown file, with a fake
embedding model (the real one is slow and not what these tests check).
"""

import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents import router as documents_router
from app.documents.ingest import index_document
from app.documents.models import EMBEDDING_DIMENSIONS, Document, DocumentChunk
from app.rag import embeddings
from tests.conftest import FakeStorage

SAMPLE_MD = Path(__file__).parent / "fixtures" / "sample.md"


@pytest.fixture
async def chat(client: AsyncClient, auth_headers: dict) -> str:
    response = await client.post("/api/chats", headers=auth_headers)
    return response.json()["id"]


@pytest.fixture
def scheduled_jobs(monkeypatch: pytest.MonkeyPatch) -> list[tuple]:
    """Records the background jobs `complete` starts, instead of running them."""
    jobs: list[tuple] = []

    async def record(document_id, file_bytes):
        jobs.append((document_id, file_bytes))

    monkeypatch.setattr(documents_router, "index_document", record)
    return jobs


async def start_upload(client: AsyncClient, headers: dict, chat_id: str, filename: str, size: int = 100):
    return await client.post(
        f"/api/chats/{chat_id}/documents", json={"filename": filename, "size_bytes": size}, headers=headers
    )


async def stored_path(db_session: AsyncSession, document_id: str) -> str:
    return await db_session.scalar(select(Document.storage_path).where(Document.id == uuid.UUID(document_id)))


# ---------- step 1: create ----------


async def test_create_document_returns_row_and_upload_url(
    client: AsyncClient, auth_headers: dict, registered_user: dict, chat: str, db_session: AsyncSession
):
    response = await start_upload(client, auth_headers, chat, "Q3 Report.PDF", 2048)

    assert response.status_code == 201
    body = response.json()
    document = body["document"]
    assert document["filename"] == "Q3 Report.PDF"
    assert document["file_type"] == "pdf"
    assert document["status"] == "pending_upload"
    # The storage path is built from ids only, never from the filename.
    path = await stored_path(db_session, document["id"])
    assert path == f"{registered_user['user']['id']}/{chat}/{document['id']}.pdf"
    assert path in body["upload_url"]


async def test_create_rejects_unsupported_type_and_large_file(
    client: AsyncClient, auth_headers: dict, chat: str
):
    for filename in ("photo.png", "script.exe", "README"):
        response = await start_upload(client, auth_headers, chat, filename)
        assert response.status_code == 415, filename

    too_big = get_settings().max_upload_mb * 1024 * 1024 + 1
    assert (await start_upload(client, auth_headers, chat, "big.pdf", too_big)).status_code == 413


async def test_create_rejects_document_over_chat_limit(
    client: AsyncClient, auth_headers: dict, chat: str, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(get_settings(), "max_documents_per_chat", 2)
    for name in ("a.md", "b.md"):
        assert (await start_upload(client, auth_headers, chat, name)).status_code == 201

    response = await start_upload(client, auth_headers, chat, "c.md")

    assert response.status_code == 400
    assert "at most 2 documents" in response.json()["detail"]


async def test_cannot_upload_into_another_users_chat(
    client: AsyncClient, other_user_headers: dict, auth_headers: dict, chat: str
):
    assert (await start_upload(client, other_user_headers, chat, "a.pdf")).status_code == 404


# ---------- step 2: complete ----------


async def test_complete_checks_file_and_starts_indexing(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_storage: FakeStorage,
    scheduled_jobs: list,
):
    document = (await start_upload(client, auth_headers, chat, "a.pdf")).json()["document"]
    fake_storage.files[await stored_path(db_session, document["id"])] = b"%PDF-1.7 real pdf bytes"

    response = await client.post(f"/api/documents/{document['id']}/complete", headers=auth_headers)

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    assert response.json()["size_bytes"] == len(b"%PDF-1.7 real pdf bytes")  # the real size, not the claim
    assert scheduled_jobs == [(uuid.UUID(document["id"]), b"%PDF-1.7 real pdf bytes")]


async def test_complete_twice_is_409(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_storage: FakeStorage,
    scheduled_jobs: list,
):
    document = (await start_upload(client, auth_headers, chat, "notes.txt")).json()["document"]
    fake_storage.files[await stored_path(db_session, document["id"])] = b"hello"
    url = f"/api/documents/{document['id']}/complete"
    assert (await client.post(url, headers=auth_headers)).status_code == 202

    assert (await client.post(url, headers=auth_headers)).status_code == 409
    assert len(scheduled_jobs) == 1


async def test_complete_before_upload_is_400_and_can_be_retried(
    client: AsyncClient, auth_headers: dict, chat: str, scheduled_jobs: list
):
    document = (await start_upload(client, auth_headers, chat, "a.pdf")).json()["document"]

    response = await client.post(f"/api/documents/{document['id']}/complete", headers=auth_headers)

    assert response.status_code == 400
    detail = (await client.get(f"/api/chats/{chat}", headers=auth_headers)).json()
    assert detail["documents"][0]["status"] == "pending_upload"


@pytest.mark.parametrize(
    ("filename", "content", "status"),
    [
        ("fake.pdf", b"MZ\x90\x00 this is an exe", 415),
        ("fake.docx", b"%PDF-1.4 not a zip", 415),
        ("latin1.txt", "café".encode("latin-1"), 415),
        ("binary.md", b"abc\x00def", 415),
    ],
)
async def test_complete_rejects_content_that_does_not_match_type(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_storage: FakeStorage,
    scheduled_jobs: list,
    filename: str,
    content: bytes,
    status: int,
):
    document = (await start_upload(client, auth_headers, chat, filename)).json()["document"]
    path = await stored_path(db_session, document["id"])
    fake_storage.files[path] = content

    response = await client.post(f"/api/documents/{document['id']}/complete", headers=auth_headers)

    assert response.status_code == status
    assert scheduled_jobs == []
    assert path in fake_storage.deleted  # a refused file is not kept
    saved = (await client.get(f"/api/chats/{chat}", headers=auth_headers)).json()["documents"][0]
    assert saved["status"] == "failed"
    assert saved["error_message"] == response.json()["detail"]


async def test_complete_rejects_real_file_over_size_limit(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_storage: FakeStorage,
    scheduled_jobs: list,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    # The browser claimed 100 bytes, then uploaded 2 MB.
    document = (await start_upload(client, auth_headers, chat, "a.pdf", 100)).json()["document"]
    fake_storage.files[await stored_path(db_session, document["id"])] = b"%PDF-" + b"0" * (2 * 1024 * 1024)

    response = await client.post(f"/api/documents/{document['id']}/complete", headers=auth_headers)

    assert response.status_code == 413
    assert scheduled_jobs == []


# ---------- view and delete ----------


async def test_view_url_opens_pdf_and_downloads_other_types(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_storage: FakeStorage,
    scheduled_jobs: list,
):
    urls = {}
    for filename, content in (("a.pdf", b"%PDF-1.7"), ("Guide.md", b"# Guide")):
        document = (await start_upload(client, auth_headers, chat, filename)).json()["document"]
        view_url = f"/api/documents/{document['id']}/view-url"
        assert (await client.get(view_url, headers=auth_headers)).status_code == 409  # not uploaded yet
        fake_storage.files[await stored_path(db_session, document["id"])] = content
        await client.post(f"/api/documents/{document['id']}/complete", headers=auth_headers)
        urls[filename] = (await client.get(view_url, headers=auth_headers)).json()["url"]

    assert "download" not in urls["a.pdf"]
    assert urls["Guide.md"].endswith("?download=Guide.md")


async def test_delete_document_removes_row_and_file(
    client: AsyncClient, auth_headers: dict, chat: str, db_session: AsyncSession, fake_storage: FakeStorage
):
    document = (await start_upload(client, auth_headers, chat, "a.pdf")).json()["document"]
    path = await stored_path(db_session, document["id"])

    response = await client.delete(f"/api/documents/{document['id']}", headers=auth_headers)

    assert response.status_code == 204
    assert path in fake_storage.deleted
    assert (await client.get(f"/api/chats/{chat}", headers=auth_headers)).json()["documents"] == []


async def test_other_users_document_is_not_found(
    client: AsyncClient, auth_headers: dict, other_user_headers: dict, chat: str
):
    document = (await start_upload(client, auth_headers, chat, "a.pdf")).json()["document"]

    for method, url in (
        ("POST", f"/api/documents/{document['id']}/complete"),
        ("GET", f"/api/documents/{document['id']}/view-url"),
        ("DELETE", f"/api/documents/{document['id']}"),
    ):
        response = await client.request(method, url, headers=other_user_headers)
        assert response.status_code == 404, url


# ---------- indexing (background job) ----------


@pytest.fixture
def fake_embeddings(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replaces the embedding model; returns the texts it was asked to embed."""
    seen: list[str] = []

    def embed(texts: list[str]) -> list[list[float]]:
        seen.extend(texts)
        return [[0.1] * EMBEDDING_DIMENSIONS for _ in texts]

    monkeypatch.setattr(embeddings, "embed_documents", embed)
    return seen


@pytest.fixture
def test_sessions(db_session: AsyncSession):
    """Lets the background job use the test's rolled-back session."""

    @asynccontextmanager
    async def use_test_session():
        yield db_session

    return use_test_session


async def processing_document(client: AsyncClient, headers: dict, chat: str, filename: str) -> uuid.UUID:
    document = (await start_upload(client, headers, chat, filename)).json()["document"]
    return uuid.UUID(document["id"])


async def test_index_document_stores_chunks_with_headings(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_embeddings: list,
    test_sessions,
):
    document_id = await processing_document(client, auth_headers, chat, "guide.md")

    await index_document(document_id, SAMPLE_MD.read_bytes(), session_maker=test_sessions)

    document = await db_session.get(Document, document_id)
    await db_session.refresh(document)
    assert document.status == "ready"
    assert document.chunk_count == 3
    chunks = list(
        await db_session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
    )
    assert [chunk.heading for chunk in chunks] == [
        "Setup guide > Installation",
        "Setup guide > Installation > Windows",
        "Setup guide > Configuration",
    ]
    assert chunks[1].content == "Use PowerShell 7. Error code E1042 means the port is busy."
    assert chunks[1].page_number is None  # only PDFs have pages
    # The heading path is embedded together with the text, for context.
    assert fake_embeddings[1].startswith("Setup guide\nInstallation\nWindows\n")


@pytest.mark.parametrize(
    ("filename", "content", "reason"),
    [
        ("empty.md", b"   \n\n  ", "No text found. Scanned files and images aren't supported."),
        ("broken.pdf", b"%PDF-1.4 not really a pdf", "This file couldn't be read. It may be damaged."),
    ],
)
async def test_index_document_marks_unreadable_files_failed(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_embeddings: list,
    test_sessions,
    filename: str,
    content: bytes,
    reason: str,
):
    document_id = await processing_document(client, auth_headers, chat, filename)

    await index_document(document_id, content, session_maker=test_sessions)

    document = await db_session.get(Document, document_id)
    await db_session.refresh(document)
    assert document.status == "failed"
    assert document.error_message == reason
    assert document.chunk_count == 0


async def test_index_document_rejects_document_over_chunk_limit(
    client: AsyncClient,
    auth_headers: dict,
    chat: str,
    db_session: AsyncSession,
    fake_embeddings: list,
    test_sessions,
    monkeypatch: pytest.MonkeyPatch,
):
    # The sample has 3 chunks; a limit of 2 plays the part of a 200+ page document.
    monkeypatch.setattr(get_settings(), "max_chunks_per_document", 2)
    document_id = await processing_document(client, auth_headers, chat, "guide.md")

    await index_document(document_id, SAMPLE_MD.read_bytes(), session_maker=test_sessions)

    document = await db_session.get(Document, document_id)
    await db_session.refresh(document)
    assert document.status == "failed"
    assert document.error_message == "This document is too long (about 200 pages at most)."
    assert fake_embeddings == []  # stopped before the slow embedding step
