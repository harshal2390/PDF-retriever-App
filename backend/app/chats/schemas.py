"""Request and response shapes for /api/chats and /api/models."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.config import get_settings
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


class QuestionRequest(BaseModel):
    """A question. `model` and `web_search` travel with each question: they are settings of
    this one question, remembered in the browser, not stored per user (D-011)."""

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    model: str = Field(default_factory=lambda: get_settings().groq_default_model)
    web_search: bool = False

    @field_validator("model")
    @classmethod
    def check_model_is_allowed(cls, value: str) -> str:
        if value not in get_settings().groq_models:
            raise ValueError("This model isn't available")
        return value


class AnswerResponse(BaseModel):
    """The saved question and answer, and the chat's title (new after the first answer)."""

    question: MessageResponse
    answer: MessageResponse
    chat_title: str


class ModelsResponse(BaseModel):
    models: list[str]
    default: str
