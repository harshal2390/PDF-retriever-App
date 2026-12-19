"""Chats: create, list, read, rename, delete, and that nobody can reach another user's chat."""

import uuid
from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import Chat
from tests.conftest import FakeStorage


async def create_chat(client: AsyncClient, headers: dict) -> dict:
    response = await client.post("/api/chats", headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_chat_starts_as_new_chat(client: AsyncClient, auth_headers: dict):
    chat = await create_chat(client, auth_headers)

    assert chat["title"] == "New chat"
    assert chat["id"]


async def test_list_shows_only_my_chats_newest_activity_first(
    client: AsyncClient, auth_headers: dict, other_user_headers: dict, db_session: AsyncSession
):
    older = await create_chat(client, auth_headers)
    newer = await create_chat(client, auth_headers)
    await create_chat(client, other_user_headers)
    # Inside one test transaction Postgres' now() never changes, so set the times by hand.
    await db_session.execute(
        update(Chat)
        .where(Chat.id == uuid.UUID(older["id"]))
        .values(updated_at=datetime(2026, 1, 1, tzinfo=UTC))
    )

    response = await client.get("/api/chats", headers=auth_headers)

    assert response.status_code == 200
    assert [chat["id"] for chat in response.json()] == [newer["id"], older["id"]]


async def test_get_chat_returns_documents_and_messages(client: AsyncClient, auth_headers: dict):
    chat = await create_chat(client, auth_headers)
    await client.post(
        f"/api/chats/{chat['id']}/documents",
        json={"filename": "notes.md", "size_bytes": 100},
        headers=auth_headers,
    )

    response = await client.get(f"/api/chats/{chat['id']}", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "New chat"
    assert [document["filename"] for document in body["documents"]] == ["notes.md"]
    assert body["messages"] == []


async def test_rename_trims_title(client: AsyncClient, auth_headers: dict):
    chat = await create_chat(client, auth_headers)

    response = await client.patch(
        f"/api/chats/{chat['id']}", json={"title": "  Q3 contracts  "}, headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Q3 contracts"


async def test_rename_rejects_empty_and_too_long_titles(client: AsyncClient, auth_headers: dict):
    chat = await create_chat(client, auth_headers)

    for title in ("   ", "x" * 201):
        response = await client.patch(f"/api/chats/{chat['id']}", json={"title": title}, headers=auth_headers)
        assert response.status_code == 422
        assert "title" in response.json()["fields"]


async def test_delete_chat_removes_it_and_its_files(
    client: AsyncClient, auth_headers: dict, fake_storage: FakeStorage
):
    chat = await create_chat(client, auth_headers)
    upload = await client.post(
        f"/api/chats/{chat['id']}/documents",
        json={"filename": "a.pdf", "size_bytes": 100},
        headers=auth_headers,
    )
    document_id = upload.json()["document"]["id"]

    response = await client.delete(f"/api/chats/{chat['id']}", headers=auth_headers)

    assert response.status_code == 204
    assert (await client.get(f"/api/chats/{chat['id']}", headers=auth_headers)).status_code == 404
    assert len(fake_storage.deleted) == 1 and fake_storage.deleted[0].endswith(f"{document_id}.pdf")


async def test_other_users_chat_is_not_found(
    client: AsyncClient, auth_headers: dict, other_user_headers: dict
):
    chat = await create_chat(client, other_user_headers)
    url = f"/api/chats/{chat['id']}"

    assert (await client.get(url, headers=auth_headers)).status_code == 404
    assert (await client.patch(url, json={"title": "Mine"}, headers=auth_headers)).status_code == 404
    assert (await client.delete(url, headers=auth_headers)).status_code == 404
    # ...and the owner still has it, unchanged.
    assert (await client.get(url, headers=other_user_headers)).json()["title"] == "New chat"


async def test_unknown_chat_is_404_and_bad_id_is_422(client: AsyncClient, auth_headers: dict):
    assert (await client.get(f"/api/chats/{uuid.uuid4()}", headers=auth_headers)).status_code == 404
    assert (await client.get("/api/chats/not-a-uuid", headers=auth_headers)).status_code == 422


async def test_chats_require_login(client: AsyncClient):
    assert (await client.get("/api/chats")).status_code == 401
    assert (await client.post("/api/chats")).status_code == 401
