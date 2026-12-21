"""Response shape for /api/dashboard."""

import uuid
from datetime import date

from pydantic import BaseModel

from app.chats.schemas import ChatResponse
from app.documents.schemas import DocumentResponse


class DayActivity(BaseModel):
    day: date  # a UTC calendar day
    questions: int


class TopDocument(BaseModel):
    """A document and how many answers used passages from it."""

    id: uuid.UUID
    chat_id: uuid.UUID
    filename: str
    file_type: str
    answer_count: int


class DashboardResponse(BaseModel):
    chat_count: int
    document_count: int
    pages_indexed: int  # pages of ready PDFs (Word/Markdown/text have no pages)
    storage_bytes: int  # total size of the uploaded files
    question_count: int
    questions_last_7_days: int
    activity: list[DayActivity]  # the last 14 days, oldest first, days without questions = 0
    top_documents: list[TopDocument]  # the 5 documents used in the most answers
    documents_needing_attention: list[DocumentResponse]  # still indexing or failed
    recent_chats: list[ChatResponse]
    recent_documents: list[DocumentResponse]
