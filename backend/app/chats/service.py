"""Chat logic: list, create, read, rename, delete.

Every query filters by the current user. A chat id that exists but belongs to
someone else gets the same 404 as one that doesn't exist, so ids of other users'
chats can't be discovered by trying them.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.chats.models import Chat, Message
from app.chats.schemas import ChatDetailResponse, ChatUpdate
from app.core import storage
from app.core.errors import AppError
from app.documents.models import Document


async def list_chats(db: AsyncSession, user: User) -> list[Chat]:
    """Newest activity first (updated_at changes on rename, and on each answer from Slice 3)."""
    result = await db.scalars(
        select(Chat).where(Chat.user_id == user.id).order_by(Chat.updated_at.desc(), Chat.id)
    )
    return list(result)


async def create_chat(db: AsyncSession, user: User) -> Chat:
    chat = Chat(user_id=user.id)
    db.add(chat)
    await db.commit()
    await db.refresh(chat)  # load title / timestamps filled by the database
    return chat


async def get_chat(db: AsyncSession, user: User, chat_id: uuid.UUID) -> Chat:
    """The user's chat, or 404. Also used by the documents service before it touches a chat."""
    chat = await db.scalar(select(Chat).where(Chat.id == chat_id, Chat.user_id == user.id))
    if chat is None:
        raise AppError(404, "Chat not found")
    return chat


async def get_chat_detail(db: AsyncSession, user: User, chat_id: uuid.UUID) -> ChatDetailResponse:
    chat = await get_chat(db, user, chat_id)
    documents = await db.scalars(
        select(Document).where(Document.chat_id == chat.id).order_by(Document.created_at, Document.id)
    )
    messages = await db.scalars(
        select(Message).where(Message.chat_id == chat.id).order_by(Message.created_at, Message.id)
    )
    return ChatDetailResponse(
        id=chat.id,
        title=chat.title,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
        documents=list(documents),
        messages=list(messages),
    )


async def rename_chat(db: AsyncSession, user: User, chat_id: uuid.UUID, data: ChatUpdate) -> Chat:
    chat = await get_chat(db, user, chat_id)
    chat.title = data.title
    await db.commit()
    await db.refresh(chat)  # updated_at is set by the database
    return chat


async def delete_chat(db: AsyncSession, user: User, chat_id: uuid.UUID) -> None:
    """Delete the chat; the database cascade removes its documents, chunks and messages.
    The files are removed from storage after the commit, so a storage problem can never
    leave rows pointing at files that are already gone."""
    chat = await get_chat(db, user, chat_id)
    paths = list(await db.scalars(select(Document.storage_path).where(Document.chat_id == chat.id)))
    await db.delete(chat)
    await db.commit()
    await storage.delete_files(paths)
