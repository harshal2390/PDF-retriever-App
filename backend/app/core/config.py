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

    groq_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    # Cached so .env is read once; tests can still override values before first use.
    return Settings()
