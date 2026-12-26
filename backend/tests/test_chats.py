"""Chats: create, list, read, rename, delete, that nobody can reach another user's chat,
and asking a question.

Ask tests replace the search, the web search and Groq with fakes: they check the response,
what is saved, and the error cases. The real search is tested in test_rag.py.
"""

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import Chat
from app.core.config import get_settings
from app.core.errors import AppError
from app.documents.models import Document
from app.rag import generator, retriever, web_search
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


# ---------- asking a question ----------

CHUNK = {
    "id": uuid.uuid4(),
    "document_id": uuid.uuid4(),
    "content": "BERT only supports 512 tokens.",
    "heading": "Limitations",
    "page_number": 16,
    "filename": "bert.pdf",
    "file_type": "pdf",
}


class FakeAI:
    """Replaces the document search, the web search and Groq; records what they were given."""

    def __init__(self) -> None:
        self.answer = "BERT reads 512 tokens [1]."
        self.error: AppError | None = None  # raised instead of answering
        self.title: str | Exception = "BERT token limit"
        self.calls: list[dict] = []
        self.searches: list[str] = []
        self.web_searches: list[str] = []

    async def write_search_question(self, question, history):
        return f"{question} (rewritten)" if history else question

    async def find_relevant_chunks(self, db, chat_id, question):
        self.searches.append(question)
        return [CHUNK]

    async def search_web(self, question):
        self.web_searches.append(question)
        return [{"title": "BERT guide", "url": "https://x.test", "content": "Web text."}]

    async def generate_answer(self, question, sources, history, model):
        self.calls.append({"question": question, "history": [m.content for m in history], "model": model})
        if self.error:
            raise self.error
        return self.answer

    async def generate_chat_title(self, question, answer):
        if isinstance(self.title, Exception):
            raise self.title
        return self.title


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch) -> FakeAI:
    fake = FakeAI()
    monkeypatch.setattr(retriever, "find_relevant_chunks", fake.find_relevant_chunks)
    monkeypatch.setattr(web_search, "search_web", fake.search_web)
    monkeypatch.setattr(generator, "write_search_question", fake.write_search_question)
    monkeypatch.setattr(generator, "generate_answer", fake.generate_answer)
    monkeypatch.setattr(generator, "generate_chat_title", fake.generate_chat_title)
    return fake


async def chat_with_ready_document(client: AsyncClient, headers: dict, db_session: AsyncSession) -> str:
    chat = await create_chat(client, headers)
    upload = await client.post(
        f"/api/chats/{chat['id']}/documents",
        json={"filename": "bert.pdf", "size_bytes": 100},
        headers=headers,
    )
    await db_session.execute(
        update(Document)
        .where(Document.id == uuid.UUID(upload.json()["document"]["id"]))
        .values(status="ready")
    )
    return chat["id"]


async def ask(client: AsyncClient, headers: dict, chat_id: str, **body):
    return await client.post(
        f"/api/chats/{chat_id}/messages", json={"question": "What are the limits?", **body}, headers=headers
    )


async def test_ask_returns_answer_saves_it_and_sets_title(
    client: AsyncClient, auth_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, auth_headers, db_session)

    response = await ask(client, auth_headers, chat_id)

    assert response.status_code == 201
    body = response.json()
    assert body["question"]["content"] == "What are the limits?"
    assert body["answer"]["content"] == "BERT reads 512 tokens [1]."
    assert body["answer"]["sources"] == [
        {
            "index": 1,
            "type": "document",
            "document_id": str(CHUNK["document_id"]),
            "filename": "bert.pdf",
            "file_type": "pdf",
            "page_number": 16,
            "heading": "Limitations",
            "content": "BERT only supports 512 tokens.",
        }
    ]
    assert body["chat_title"] == "BERT token limit"
    assert ai.calls[0]["model"] == "openai/gpt-oss-120b"  # the default when none is sent
    assert ai.web_searches == []  # web search is off unless asked for

    chat = (await client.get(f"/api/chats/{chat_id}", headers=auth_headers)).json()
    assert chat["title"] == "BERT token limit"
    saved = {message["role"]: message for message in chat["messages"]}
    assert saved["user"]["id"] == body["question"]["id"]
    assert saved["assistant"]["id"] == body["answer"]["id"]


async def test_follow_up_sends_history_and_keeps_title(
    client: AsyncClient, auth_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, auth_headers, db_session)
    await ask(client, auth_headers, chat_id)
    ai.title = "Should not be used"

    response = await ask(client, auth_headers, chat_id, question="And the second one?")

    assert response.json()["chat_title"] == "BERT token limit"
    # The search gets the rewritten question; the answer and the chat keep the user's own words.
    assert ai.searches == ["What are the limits?", "And the second one? (rewritten)"]
    assert ai.calls[1]["question"] == "And the second one?"
    # Saved in asking order, question before its answer (both are saved in one transaction,
    # so they must not share a timestamp). History goes to Groq in the same order.
    assert ai.calls[1]["history"] == ["What are the limits?", "BERT reads 512 tokens [1]."]
    chat = (await client.get(f"/api/chats/{chat_id}", headers=auth_headers)).json()
    assert [(message["role"], message["content"]) for message in chat["messages"]] == [
        ("user", "What are the limits?"),
        ("assistant", "BERT reads 512 tokens [1]."),
        ("user", "And the second one?"),
        ("assistant", "BERT reads 512 tokens [1]."),
    ]


async def test_web_search_adds_web_sources_after_documents(
    client: AsyncClient, auth_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, auth_headers, db_session)

    response = await ask(client, auth_headers, chat_id, web_search=True, model="openai/gpt-oss-20b")

    sources = response.json()["answer"]["sources"]
    assert [(source["index"], source["type"]) for source in sources] == [(1, "document"), (2, "web")]
    assert sources[1] == {
        "index": 2,
        "type": "web",
        "title": "BERT guide",
        "url": "https://x.test",
        "content": "Web text.",
    }
    assert ai.calls[0]["model"] == "openai/gpt-oss-20b"


async def test_ask_needs_a_ready_document_or_web_search(client: AsyncClient, auth_headers: dict, ai: FakeAI):
    chat = await create_chat(client, auth_headers)

    response = await ask(client, auth_headers, chat["id"])

    assert response.status_code == 400
    assert "turn on web search" in response.json()["detail"]
    # With web search on, a chat without documents can be asked.
    assert (await ask(client, auth_headers, chat["id"], web_search=True)).status_code == 201


async def test_ask_rejects_unknown_model_and_empty_question(
    client: AsyncClient, auth_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, auth_headers, db_session)

    response = await ask(client, auth_headers, chat_id, model="gpt-9")
    assert response.status_code == 422
    assert response.json()["fields"]["model"] == "This model isn't available"

    response = await ask(client, auth_headers, chat_id, question="   ")
    assert response.status_code == 422
    assert "question" in response.json()["fields"]


async def test_cannot_ask_in_another_users_chat(
    client: AsyncClient, auth_headers: dict, other_user_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, other_user_headers, db_session)

    response = await ask(client, auth_headers, chat_id)

    assert response.status_code == 404
    assert ai.calls == []


async def test_ai_error_is_returned_and_nothing_is_saved(
    client: AsyncClient, auth_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, auth_headers, db_session)
    ai.error = AppError(429, "The AI service is busy, try again in a minute.")

    response = await ask(client, auth_headers, chat_id)

    assert response.status_code == 429
    assert response.json() == {"detail": "The AI service is busy, try again in a minute."}
    chat = (await client.get(f"/api/chats/{chat_id}", headers=auth_headers)).json()
    assert chat["messages"] == []
    assert chat["title"] == "New chat"


async def test_failed_title_does_not_break_the_answer(
    client: AsyncClient, auth_headers: dict, db_session: AsyncSession, ai: FakeAI
):
    chat_id = await chat_with_ready_document(client, auth_headers, db_session)
    ai.title = RuntimeError("Groq is down")

    response = await ask(client, auth_headers, chat_id)

    assert response.status_code == 201
    assert response.json()["chat_title"] == "New chat"


async def test_models_lists_allowed_models_and_default(client: AsyncClient, auth_headers: dict):
    response = await client.get("/api/models", headers=auth_headers)

    assert response.status_code == 200
    settings = get_settings()
    assert response.json() == {"models": settings.groq_models, "default": settings.groq_default_model}
    assert (await client.get("/api/models")).status_code == 401
