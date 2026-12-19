"""Document logic: the upload steps, the view link and delete (flow: docs/flow.md).

Upload happens in two calls, so the file goes straight from the browser to Supabase:
1. create_document: check name/size/limits, create the row (pending_upload) and a
   signed upload URL for a path built from ids.
2. complete_upload: after the browser's upload, download the real file and check its
   size and first bytes. Only then does it become `processing` and get indexed
   (the router starts ingest.index_document in the background).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.chats.service import get_chat
from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError
from app.documents.models import Document
from app.documents.schemas import DocumentCreate, DocumentResponse, UploadTicketResponse

SUPPORTED_TYPES = ("pdf", "docx", "md", "txt")
UNSUPPORTED_TYPE = "Only PDF, Word (.docx), Markdown (.md) and text (.txt) files are supported"


async def get_document(db: AsyncSession, user: User, document_id: uuid.UUID, lock: bool = False) -> Document:
    """The user's document, or 404. `lock` holds the row until commit, so two
    "complete" calls for one document can't both pass the status check."""
    query = select(Document).where(Document.id == document_id, Document.user_id == user.id)
    document = await db.scalar(query.with_for_update() if lock else query)
    if document is None:
        raise AppError(404, "Document not found")
    return document


async def create_document(
    db: AsyncSession, user: User, chat_id: uuid.UUID, data: DocumentCreate
) -> UploadTicketResponse:
    settings = get_settings()
    chat = await get_chat(db, user, chat_id)

    file_type = data.filename.rpartition(".")[2].lower() if "." in data.filename else ""
    if file_type not in SUPPORTED_TYPES:
        raise AppError(415, UNSUPPORTED_TYPE)
    if data.size_bytes > settings.max_upload_mb * 1024 * 1024:
        raise AppError(413, f"Files can be at most {settings.max_upload_mb} MB")

    count = await db.scalar(select(func.count()).select_from(Document).where(Document.chat_id == chat.id))
    if count >= settings.max_documents_per_chat:
        raise AppError(400, f"A chat can hold at most {settings.max_documents_per_chat} documents")

    document_id = uuid.uuid4()
    document = Document(
        id=document_id,
        chat_id=chat.id,
        user_id=user.id,
        filename=data.filename.strip(),
        file_type=file_type,
        size_bytes=data.size_bytes,
        # Built from ids only: the user's filename can never change where the file goes.
        storage_path=f"{user.id}/{chat.id}/{document_id}.{file_type}",
    )
    # Ask Supabase first: if storage is down we answer 502 and no half-made row is left.
    upload_url = await storage.create_upload_url(document.storage_path)
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return UploadTicketResponse(document=DocumentResponse.model_validate(document), upload_url=upload_url)


async def complete_upload(db: AsyncSession, user: User, document_id: uuid.UUID) -> tuple[Document, bytes]:
    """Check the uploaded file and mark it `processing`. Returns the document and the
    file's bytes, which the router hands to the background indexing job (one download)."""
    settings = get_settings()
    document = await get_document(db, user, document_id, lock=True)
    if document.status != "pending_upload":
        raise AppError(409, "This file has already been uploaded")

    file_bytes = await storage.download_file(document.storage_path)

    # The real file must be what its name says. Checked on the bytes, because the
    # browser's own size and type claims can be anything.
    is_text = b"\x00" not in file_bytes
    try:
        file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        is_text = False

    if len(file_bytes) > settings.max_upload_mb * 1024 * 1024:
        error = (413, f"Files can be at most {settings.max_upload_mb} MB")
    elif document.file_type == "pdf" and not file_bytes.startswith(b"%PDF-"):
        error = (415, "This file is not a valid PDF")
    elif document.file_type == "docx" and not file_bytes.startswith(b"PK\x03\x04"):
        # A .docx is a ZIP archive, and every ZIP starts with these 4 bytes.
        error = (415, "This file is not a valid Word (.docx) document")
    elif document.file_type in ("md", "txt") and not is_text:
        error = (415, "Text and Markdown files must be UTF-8 text")
    else:
        error = None

    if error:
        document.status = "failed"
        document.error_message = error[1]
        await db.commit()
        await storage.delete_files([document.storage_path])  # don't keep a file we refused
        raise AppError(*error)

    document.size_bytes = len(file_bytes)
    document.status = "processing"
    await db.commit()
    return document, file_bytes


async def get_view_url(db: AsyncSession, user: User, document_id: uuid.UUID) -> str:
    document = await get_document(db, user, document_id)
    if document.status == "pending_upload":
        raise AppError(409, "This file hasn't been uploaded yet")
    # PDFs open in the browser; the browser can't show Word/Markdown/text nicely, so
    # those download under their original name.
    download_as = None if document.file_type == "pdf" else document.filename
    return await storage.create_view_url(document.storage_path, download_as)


async def delete_document(db: AsyncSession, user: User, document_id: uuid.UUID) -> None:
    """Delete the row (its chunks go with it by cascade), then the file."""
    document = await get_document(db, user, document_id)
    path = document.storage_path
    await db.delete(document)
    await db.commit()
    await storage.delete_files([path])
