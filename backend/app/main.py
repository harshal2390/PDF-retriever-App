"""Builds the FastAPI app: CORS, error handlers, routers and the health check.

Run in development:  uv run fastapi dev app/main.py   (http://localhost:8000/docs)
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.core.database import DbSession
from app.core.errors import register_error_handlers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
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


@app.get("/api/health", tags=["health"])
async def health_check(db: DbSession) -> JSONResponse:
    """200 when the API and the database work; 503 when the database is unreachable."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        logging.getLogger("documind").exception("Health check: database unreachable")
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "down"})
    return JSONResponse(content={"status": "ok", "database": "up"})
