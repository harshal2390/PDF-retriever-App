"""Dashboard numbers of the current user: counts, question activity, the most used documents,
documents that need attention, and the latest chats and documents.
Documents carry user_id (spec section 6), so document queries are one simple filter; messages
are reached through their chat."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Date, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.chats.models import Chat, Message
from app.dashboard.schemas import DashboardResponse, DayActivity, TopDocument
from app.documents.models import Document

RECENT_ITEMS = 5
ACTIVITY_DAYS = 14

# Every document source of every answer in my chats, counted once per answer. Joining
# documents drops sources whose document was deleted since.
TOP_DOCUMENTS_SQL = text("""
    SELECT d.id, d.chat_id, d.filename, d.file_type, count(DISTINCT m.id) AS answer_count
    FROM messages m
    JOIN chats c ON c.id = m.chat_id
    CROSS JOIN LATERAL jsonb_array_elements(m.sources) AS source
    JOIN documents d ON d.id = (source ->> 'document_id')::uuid
    WHERE c.user_id = :user_id AND m.role = 'assistant' AND source ->> 'type' = 'document'
    GROUP BY d.id
    ORDER BY answer_count DESC, d.filename
    LIMIT :limit
""")


async def get_dashboard(db: AsyncSession, user: User) -> DashboardResponse:
    chat_count = await db.scalar(select(func.count()).select_from(Chat).where(Chat.user_id == user.id))
    document_count, pages_indexed, storage_bytes = (
        await db.execute(
            select(
                func.count(),
                # Only pages that are really searchable count as "indexed".
                func.coalesce(func.sum(Document.page_count).filter(Document.status == "ready"), 0),
                # A document still waiting for its upload has no file yet.
                func.coalesce(func.sum(Document.size_bytes).filter(Document.status != "pending_upload"), 0),
            ).where(Document.user_id == user.id)
        )
    ).one()

    # Questions = my messages with role "user". Days are UTC days: close enough for a chart.
    today = datetime.now(UTC).date()
    first_day = today - timedelta(days=ACTIVITY_DAYS - 1)
    question_day = cast(func.timezone("UTC", Message.created_at), Date)
    is_my_question = (Chat.user_id == user.id) & (Message.role == "user")
    question_count = await db.scalar(
        select(func.count(Message.id)).join(Chat, Chat.id == Message.chat_id).where(is_my_question)
    )
    per_day = dict(
        (
            await db.execute(
                select(question_day, func.count())
                .join(Chat, Chat.id == Message.chat_id)
                .where(is_my_question, question_day >= first_day)
                .group_by(question_day)
            )
        ).all()
    )
    activity = [
        DayActivity(day=day, questions=per_day.get(day, 0))
        for day in (first_day + timedelta(days=offset) for offset in range(ACTIVITY_DAYS))
    ]

    top_documents = (await db.execute(TOP_DOCUMENTS_SQL, {"user_id": user.id, "limit": RECENT_ITEMS})).all()
    documents_needing_attention = await db.scalars(
        select(Document)
        .where(Document.user_id == user.id, Document.status.in_(["processing", "failed"]))
        .order_by(Document.created_at.desc(), Document.id)
        .limit(RECENT_ITEMS)
    )
    recent_chats = await db.scalars(
        select(Chat)
        .where(Chat.user_id == user.id)
        .order_by(Chat.updated_at.desc(), Chat.id)
        .limit(RECENT_ITEMS)
    )
    recent_documents = await db.scalars(
        select(Document)
        .where(Document.user_id == user.id)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(RECENT_ITEMS)
    )
    return DashboardResponse(
        chat_count=chat_count,
        document_count=document_count,
        pages_indexed=pages_indexed,
        storage_bytes=storage_bytes,
        question_count=question_count,
        questions_last_7_days=sum(day.questions for day in activity[-7:]),
        activity=activity,
        top_documents=[TopDocument.model_validate(row._mapping) for row in top_documents],
        documents_needing_attention=list(documents_needing_attention),
        recent_chats=list(recent_chats),
        recent_documents=list(recent_documents),
    )
