"""HTTP endpoints for documents. No logic here: each route calls the service.
The only extra step is in `complete`: starting the background indexing job,
which is HTTP plumbing (FastAPI runs it after the 202 response is sent)."""

import uuid

from fastapi import APIRouter, BackgroundTasks, status

from app.auth.dependencies import CurrentUser
from app.core.database import DbSession
from app.documents import service
from app.documents.ingest import index_document
from app.documents.schemas import DocumentCreate, DocumentResponse, UploadTicketResponse, ViewUrlResponse

router = APIRouter(prefix="/api", tags=["documents"])


@router.post("/chats/{chat_id}/documents", status_code=status.HTTP_201_CREATED)
async def create_document(
    chat_id: uuid.UUID, data: DocumentCreate, user: CurrentUser, db: DbSession
) -> UploadTicketResponse:
    """Step 1 of an upload: the document row and a signed URL to PUT the file to.
    415 unsupported type, 413 too large, 400 chat already has 20 documents."""
    return await service.create_document(db, user, chat_id, data)


@router.post("/documents/{document_id}/complete", status_code=status.HTTP_202_ACCEPTED)
async def complete_upload(
    document_id: uuid.UUID, user: CurrentUser, db: DbSession, background_tasks: BackgroundTasks
) -> DocumentResponse:
    """Step 2: the file is uploaded. Checks it and starts indexing (202: accepted, not done).
    400 not uploaded, 409 already completed, 413/415 the real file is too large or wrong type."""
    document, file_bytes = await service.complete_upload(db, user, document_id)
    background_tasks.add_task(index_document, document.id, file_bytes)
    return DocumentResponse.model_validate(document)


@router.get("/documents/{document_id}/view-url")
async def get_view_url(document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ViewUrlResponse:
    """A link to the original file, valid for 5 minutes."""
    return ViewUrlResponse(url=await service.get_view_url(db, user, document_id))


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    """Delete the document, its chunks and its file."""
    await service.delete_document(db, user, document_id)
