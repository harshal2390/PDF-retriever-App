"""Dashboard: counts, activity, most used documents and recent items, only ever of the
current user."""

import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import Message
from app.documents.models import Document


async def add_document(client: AsyncClient, headers: dict, chat_id: str, filename: str) -> str:
    response = await client.post(
        f"/api/chats/{chat_id}/documents", json={"filename": filename, "size_bytes": 100}, headers=headers
    )
    return response.json()["document"]["id"]


async def test_dashboard_counts_and_recent_items(
    client: AsyncClient, auth_headers: dict, other_user_headers: dict, db_session: AsyncSession
):
    chat_id = (await client.post("/api/chats", headers=auth_headers)).json()["id"]
    await client.post("/api/chats", headers=auth_headers)
    ready_pdf = await add_document(client, auth_headers, chat_id, "ready.pdf")
    failed_pdf = await add_document(client, auth_headers, chat_id, "failed.pdf")
    await add_document(client, auth_headers, chat_id, "notes.md")
    await db_session.execute(
        update(Document).where(Document.id == uuid.UUID(ready_pdf)).values(status="ready", page_count=12)
    )
    await db_session.execute(
        update(Document).where(Document.id == uuid.UUID(failed_pdf)).values(status="failed", page_count=30)
    )
    # Another user's data must not count.
    other_chat = (await client.post("/api/chats", headers=other_user_headers)).json()["id"]
    await add_document(client, other_user_headers, other_chat, "theirs.pdf")

    response = await client.get("/api/dashboard", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["chat_count"] == 2
    assert body["document_count"] == 3
    assert body["pages_indexed"] == 12  # only ready documents count as indexed
    # 100 bytes each: ready.pdf and failed.pdf. notes.md is still waiting for its upload.
    assert body["storage_bytes"] == 200
    # Still uploading (pending_upload) is not "needing attention"; failed is.
    assert [document["filename"] for document in body["documents_needing_attention"]] == ["failed.pdf"]
    assert len(body["recent_chats"]) == 2
    assert {document["filename"] for document in body["recent_documents"]} == {
        "ready.pdf",
        "failed.pdf",
        "notes.md",
    }
    assert all(document["chat_id"] == chat_id for document in body["recent_documents"])


async def test_dashboard_activity_and_most_used_documents(
    client: AsyncClient, auth_headers: dict, other_user_headers: dict, db_session: AsyncSession
):
    chat_id = (await client.post("/api/chats", headers=auth_headers)).json()["id"]
    bert = await add_document(client, auth_headers, chat_id, "bert.pdf")
    gpt = await add_document(client, auth_headers, chat_id, "gpt.pdf")
    now = datetime.now(UTC)
    chat = uuid.UUID(chat_id)

    def source(document_id: str) -> dict:
        return {"index": 1, "type": "document", "document_id": document_id}

    db_session.add_all(
        [
            # Today: two questions. bert.pdf is used by both answers (twice in the first one,
            # which still counts once), gpt.pdf by one; the web source is not a document.
            Message(chat_id=chat, role="user", content="q1", created_at=now),
            Message(
                chat_id=chat,
                role="assistant",
                content="a1",
                sources=[source(bert), source(bert), {"index": 3, "type": "web", "url": "https://x.test"}],
                created_at=now,
            ),
            Message(chat_id=chat, role="user", content="q2", created_at=now),
            Message(
                chat_id=chat,
                role="assistant",
                content="a2",
                sources=[source(bert), source(gpt)],
                created_at=now,
            ),
            # 10 days ago: in the chart, not in the last 7 days. 30 days ago: only in the total.
            Message(chat_id=chat, role="user", content="q3", created_at=now - timedelta(days=10)),
            Message(chat_id=chat, role="user", content="q4", created_at=now - timedelta(days=30)),
        ]
    )
    # Another user's questions must not count.
    other_chat = (await client.post("/api/chats", headers=other_user_headers)).json()["id"]
    db_session.add(Message(chat_id=uuid.UUID(other_chat), role="user", content="theirs", created_at=now))
    await db_session.flush()

    body = (await client.get("/api/dashboard", headers=auth_headers)).json()

    assert body["question_count"] == 4
    assert body["questions_last_7_days"] == 2
    activity = body["activity"]
    assert len(activity) == 14
    assert activity[-1] == {"day": now.date().isoformat(), "questions": 2}
    assert activity[-11] == {"day": (now - timedelta(days=10)).date().isoformat(), "questions": 1}
    assert sum(day["questions"] for day in activity) == 3
    assert [(document["filename"], document["answer_count"]) for document in body["top_documents"]] == [
        ("bert.pdf", 2),
        ("gpt.pdf", 1),
    ]
    assert body["top_documents"][0]["chat_id"] == chat_id


async def test_dashboard_of_new_user_is_empty_and_lists_at_most_five(client: AsyncClient, auth_headers: dict):
    empty = (await client.get("/api/dashboard", headers=auth_headers)).json()
    assert empty | {"activity": None} == {
        "chat_count": 0,
        "document_count": 0,
        "pages_indexed": 0,
        "storage_bytes": 0,
        "question_count": 0,
        "questions_last_7_days": 0,
        "activity": None,
        "top_documents": [],
        "documents_needing_attention": [],
        "recent_chats": [],
        "recent_documents": [],
    }
    assert [day["questions"] for day in empty["activity"]] == [0] * 14
    for _ in range(6):
        await client.post("/api/chats", headers=auth_headers)

    body = (await client.get("/api/dashboard", headers=auth_headers)).json()

    assert body["chat_count"] == 6
    assert len(body["recent_chats"]) == 5


async def test_dashboard_requires_login(client: AsyncClient):
    assert (await client.get("/api/dashboard")).status_code == 401
