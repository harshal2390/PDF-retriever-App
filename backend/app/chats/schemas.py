"""Request and response shapes for /api/chats."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.documents.schemas import DocumentResponse


class ChatUpdate(BaseModel):
    # Spaces around the title are removed first, so "   " counts as empty.
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    sources: list
    created_at: datetime


class ChatDetailResponse(ChatResponse):
    """One chat with everything the chat page shows. The page also polls this while a
    document is processing, so one request updates the whole page."""

    documents: list[DocumentResponse]
    messages: list[MessageResponse]
