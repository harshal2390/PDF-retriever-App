"""Request and response shapes for documents.

The client sends only the file's name and size. The file type comes from the
extension and is checked again against the real bytes after upload; the client's
own claim about the type is never trusted.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chat_id: uuid.UUID
    filename: str
    file_type: str
    size_bytes: int
    status: str  # pending_upload → processing → ready | failed
    error_message: str | None
    page_count: int | None
    chunk_count: int
    created_at: datetime


class UploadTicketResponse(BaseModel):
    """The new document plus where the browser should PUT the file."""

    document: DocumentResponse
    upload_url: str


class ViewUrlResponse(BaseModel):
    url: str
