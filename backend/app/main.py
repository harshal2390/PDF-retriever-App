"""Builds the FastAPI app: startup work, CORS, error handlers, routers, the health check and
the list of answer models.

Run in development:  uv run fastapi dev app/main.py   (http://localhost:8000/docs)
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text, update

from app.auth.dependencies import CurrentUser
from app.auth.router import router as auth_router
from app.chats.router import router as chats_router
from app.chats.schemas import ModelsResponse
from app.core.config import get_settings
from app.core.database import DbSession, SessionLocal
from app.core.errors import register_error_handlers
from app.dashboard.router import router as dashboard_router
from app.documents.ingest import get_document_pipeline
from app.documents.models import Document
from app.documents.router import router as documents_router
from app.rag.embeddings import get_embedding_model
from app.rag.retriever import get_reranker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("documind")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once before the first request (and the part after `yield` at shutdown)."""
    # Load the models now, so the first upload or question doesn't wait for them. In a thread,
    # because loading is blocking (and downloads the models on the very first run).
    model = await asyncio.to_thread(get_embedding_model)
    logger.info("Embedding model loaded on %s", model.device)  # cuda:0 on the laptop, cpu on the server
    reranker = await asyncio.to_thread(get_reranker)
    logger.info("Reranker loaded on %s", reranker.device)
    await asyncio.to_thread(get_document_pipeline)

    # Background jobs live in this process, so a restart stops them half way. Their
    # documents would show "processing" forever; mark them failed so the user can retry.
    async with SessionLocal() as db:
        result = await db.execute(
            update(Document)
            .where(Document.status == "processing")
            .values(status="failed", error_message="Indexing was interrupted. Please upload the file again.")
        )
        await db.commit()
        if result.rowcount:
            logger.warning("Marked %d interrupted document(s) as failed", result.rowcount)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="DocuMind AI API",
    description="Chat with your documents: hybrid retrieval and answers with citations.",
    version="1.0.0",
)

# Only our frontend may call the API from a browser. No cookies are used
# (the JWT travels in the Authorization header), so credentials stay off.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_url],
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

register_error_handlers(app)
app.include_router(auth_router)
app.include_router(chats_router)
app.include_router(documents_router)
app.include_router(dashboard_router)


@app.get("/api/health", tags=["health"])
async def health_check(db: DbSession) -> JSONResponse:
    """200 when the API and the database work; 503 when the database is unreachable."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        logging.getLogger("documind").exception("Health check: database unreachable")
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "down"})
    return JSONResponse(content={"status": "ok", "database": "up"})


@app.get("/api/models", tags=["chats"])
async def list_models(user: CurrentUser) -> ModelsResponse:
    """The Groq models a question may use, and the default (from server config, D-024)."""
    settings = get_settings()
    return ModelsResponse(models=settings.groq_models, default=settings.groq_default_model)
