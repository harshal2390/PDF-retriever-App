"""App settings, read once from environment variables / backend/.env.

Every secret and environment-specific value lives here, so no other file
reads os.environ directly. The app refuses to start if a required value is
missing or too weak.
"""

from functools import lru_cache

from pydantic import Field  # type: ignore
from pydantic_settings import BaseSettings, SettingsConfigDict  # pyright: ignore[reportMissingImports]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # PostgreSQL with the asyncpg driver, e.g.
    # postgresql+asyncpg://postgres:<password>@localhost:5432/documindAI
    database_url: str

    # HS256 signing key. 32+ characters so it can't be guessed by brute force.
    jwt_secret: str = Field(min_length=32)
    jwt_expires_minutes: int = 60 * 24  # 1 day (D-004)

    # The only origin allowed to call the API from a browser (CORS).
    frontend_url: str = "http://localhost:5173"

    # Groq (D-011, D-024). A question may only use a model from this list; the frontend
    # reads it with GET /api/models. In .env, a list is written as JSON: ["a", "b"].
    groq_api_key: str = ""
    groq_models: list[str] = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
    groq_default_model: str = "openai/gpt-oss-120b"
    groq_title_model: str = "openai/gpt-oss-20b"  # titles are short: the smallest, fastest model

    # Web search (D-029): free key at tavily.com. Empty = the web toggle answers from documents only.
    tavily_api_key: str = ""

    # Cross-encoder that re-scores the search candidates (D-025). Runs locally like the embeddings.
    # MiniLM: small and English-only, ~8x faster than bge-reranker-base on a CPU, and it ranked
    # better on our test question.
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    # The best 3 passages are always sent; the 4th to 6th only if they score at least this (0-100).
    # Low, because right passages often score below 1 when the question uses other words (D-034).
    reranker_min_score: float = 0.3

    # Supabase Storage (D-006). The secret key bypasses storage rules, so it stays
    # on the server; the browser only ever gets short-lived signed URLs.
    supabase_url: str
    supabase_service_key: str
    supabase_bucket: str = "documents"

    # Upload limits (spec 3.3). Word/Markdown/text files have no pages, so every file is
    # also capped by chunk count: 800 chunks is roughly 200 dense pages.
    max_upload_mb: int = 20
    max_documents_per_chat: int = 20
    max_pdf_pages: int = 200
    max_chunks_per_document: int = 800


@lru_cache
def get_settings() -> Settings:
    # Cached so .env is read once; tests can still override values before first use.
    return Settings()
