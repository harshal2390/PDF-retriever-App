"""Chat logic: list, create, read, rename, delete, and asking a question.

Every query filters by the current user. A chat id that exists but belongs to
someone else gets the same 404 as one that doesn't exist, so ids of other users'
chats can't be discovered by trying them.
"""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.chats.models import Chat, Message
from app.chats.schemas import AnswerResponse, ChatDetailResponse, ChatUpdate, MessageResponse, QuestionRequest
from app.core import storage
from app.core.errors import AppError
from app.documents.models import Document
from app.rag import generator, retriever, web_search

logger = logging.getLogger("documind")

DEFAULT_TITLE = "New chat"  # same as the column's server default
HISTORY_MESSAGES = 6


async def list_chats(db: AsyncSession, user: User) -> list[Chat]:
    """Newest activity first (updated_at changes on rename and on each answer)."""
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


async def ask_question(
    db: AsyncSession, user: User, chat_id: uuid.UUID, data: QuestionRequest
) -> AnswerResponse:
    """Answers one question (flow: docs/flow.md section 3):
    check → rewrite a follow-up → search documents (and the web) → Groq writes the answer → save → title.

    The question and the answer are saved together, only once the answer exists: if Groq
    fails (429 / 502), nothing is saved and the user can simply ask again.
    """
    # Both messages are saved in one transaction at the end, so the database default (now() =
    # the transaction's start time) would give them the same time and their order would
    # depend on the random ids. Each gets its real time instead.
    asked_at = datetime.now(UTC)
    chat = await get_chat(db, user, chat_id)
    if not data.web_search:
        ready_count = await db.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.chat_id == chat.id, Document.status == "ready")
        )
        if not ready_count:
            raise AppError(400, "Add a document and wait until it's ready, or turn on web search.")

    # The last messages, oldest first, so follow-ups like "and the second one?" make sense.
    recent = await db.scalars(
        select(Message)
        .where(Message.chat_id == chat.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(HISTORY_MESSAGES)
    )
    history = list(recent)[::-1]
    search_question = await generator.write_search_question(data.question, history)

    # The web search takes a few seconds, so it runs at the same time as the document search.
    if data.web_search:
        chunks, web_results = await asyncio.gather(
            retriever.find_relevant_chunks(db, chat.id, search_question),
            web_search.search_web(search_question),
        )
    else:
        chunks, web_results = await retriever.find_relevant_chunks(db, chat.id, search_question), []

    # Numbered once, here: the prompt, the [n] citations and the sources panel all use these
    # numbers. Stored with the answer as a snapshot (still readable after a document is deleted).
    sources: list[dict] = []
    for chunk in chunks:
        sources.append(
            {
                "index": len(sources) + 1,
                "type": "document",
                "document_id": str(chunk["document_id"]),
                "filename": chunk["filename"],
                "file_type": chunk["file_type"],
                "page_number": chunk["page_number"],
                "heading": chunk["heading"],
                "content": chunk["content"],
            }
        )
    for result in web_results:
        sources.append({"index": len(sources) + 1, "type": "web", **result})

    answer = await generator.generate_answer(data.question, sources, history, data.model)

    # A title once the chat has its first real answer. A failed title isn't worth an error:
    # the answer is there, and the next answer tries again.
    title = chat.title
    if chat.title == DEFAULT_TITLE:
        try:
            title = await generator.generate_chat_title(data.question, answer) or DEFAULT_TITLE
        except Exception:
            logger.warning("Could not generate a title for chat %s", chat.id, exc_info=True)

    question_message = Message(chat_id=chat.id, role="user", content=data.question, created_at=asked_at)
    answer_message = Message(
        chat_id=chat.id, role="assistant", content=answer, sources=sources, created_at=datetime.now(UTC)
    )
    db.add_all([question_message, answer_message])
    # A new answer moves the chat to the top of the sidebar.
    await db.execute(update(Chat).where(Chat.id == chat.id).values(title=title, updated_at=func.now()))
    await db.commit()
    return AnswerResponse(
        question=MessageResponse.model_validate(question_message),
        answer=MessageResponse.model_validate(answer_message),
        chat_title=title,
    )
