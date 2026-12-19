"""Test setup: a real Postgres (the same `documindAI` database, D-017), but every
test runs inside a transaction that is rolled back at the end.

How it works:
1. Open one connection and BEGIN a transaction.
2. Give the app a session bound to that connection. "create_savepoint" turns the
   app's own commit()/rollback() calls into SAVEPOINTs inside our transaction.
3. After the test: ROLLBACK, so nothing the test wrote is kept.
Run `uv run alembic upgrade head` once before testing (the tables must exist).

Outside services are never called: Supabase is replaced by an in-memory fake for
every test (`fake_storage`), and tests that index use a fake embedding model.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core import storage
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.main import app


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    # NullPool: each test gets its own event loop, and pooled connections can't
    # be shared between event loops.
    engine = create_async_engine(get_settings().database_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """HTTP client that calls the app in memory, using the rolled-back session."""

    async def use_test_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = use_test_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def registered_user(client: AsyncClient) -> dict:
    """A fresh account; returns {"email", "password", "token", "user"}.
    Random email so it never clashes with real accounts in the database."""
    email = f"test-{uuid.uuid4().hex[:10]}@mail.com"
    password = "Pass@123"
    response = await client.post(
        "/api/auth/register", json={"name": "Test User", "email": email, "password": password}
    )
    assert response.status_code == 201, response.text
    return {"email": email, "password": password, **response.json()}


@pytest_asyncio.fixture
async def auth_headers(registered_user: dict) -> dict:
    return {"Authorization": f"Bearer {registered_user['token']}"}


@pytest_asyncio.fixture
async def other_user_headers(client: AsyncClient) -> dict:
    """A second account, for "can't touch another user's data" tests."""
    response = await client.post(
        "/api/auth/register",
        json={"name": "Other", "email": f"test-{uuid.uuid4().hex[:10]}@mail.com", "password": "Pass@123"},
    )
    return {"Authorization": f"Bearer {response.json()['token']}"}


class FakeStorage:
    """Stands in for app/core/storage.py: files live in a dict, URLs are fake.
    Tests put bytes in `files` to play the browser's upload."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.deleted: list[str] = []

    async def create_upload_url(self, path: str) -> str:
        return f"https://storage.test/upload/{path}?token=test"

    async def download_file(self, path: str) -> bytes:
        if path not in self.files:
            raise AppError(400, "The file hasn't been uploaded yet. Please upload it again.")
        return self.files[path]

    async def create_view_url(self, path: str, download_as: str | None = None) -> str:
        return f"https://storage.test/view/{path}" + (f"?download={download_as}" if download_as else "")

    async def delete_files(self, paths: list[str]) -> None:
        self.deleted.extend(paths)
        for path in paths:
            self.files.pop(path, None)


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch: pytest.MonkeyPatch) -> FakeStorage:
    fake = FakeStorage()
    for name in ("create_upload_url", "download_file", "create_view_url", "delete_files"):
        monkeypatch.setattr(storage, name, getattr(fake, name))
    return fake
