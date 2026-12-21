"""HTTP endpoints for /api/chats. No logic here: each route calls the service."""

import uuid

from fastapi import APIRouter, status

from app.auth.dependencies import CurrentUser
from app.chats import service
from app.chats.schemas import AnswerResponse, ChatDetailResponse, ChatResponse, ChatUpdate, QuestionRequest
from app.core.database import DbSession

router = APIRouter(prefix="/api/chats", tags=["chats"])


@router.get("")
async def list_chats(user: CurrentUser, db: DbSession) -> list[ChatResponse]:
    """My chats, newest activity first (the sidebar list)."""
    return await service.list_chats(db, user)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_chat(user: CurrentUser, db: DbSession) -> ChatResponse:
    """A new empty chat titled "New chat"."""
    return await service.create_chat(db, user)


@router.get("/{chat_id}")
async def get_chat(chat_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ChatDetailResponse:
    """The chat with its documents and messages. 404 if it isn't mine."""
    return await service.get_chat_detail(db, user, chat_id)


@router.patch("/{chat_id}")
async def rename_chat(chat_id: uuid.UUID, data: ChatUpdate, user: CurrentUser, db: DbSession) -> ChatResponse:
    """Rename. 422 if the title is empty or longer than 200 characters."""
    return await service.rename_chat(db, user, chat_id, data)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(chat_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    """Delete the chat with its documents, files and messages."""
    await service.delete_chat(db, user, chat_id)


@router.post("/{chat_id}/messages", status_code=status.HTTP_201_CREATED)
async def ask_question(
    chat_id: uuid.UUID, data: QuestionRequest, user: CurrentUser, db: DbSession
) -> AnswerResponse:
    """Ask a question; returns the saved question and answer once Groq has finished.
    404 not my chat, 400 no ready document and web search off, 422 unknown model,
    429 Groq's limit reached, 502 Groq failed."""
    return await service.ask_question(db, user, chat_id, data)
