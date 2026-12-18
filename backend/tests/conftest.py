"""Test setup: a real Postgres (the same `documindAI` database, D-017), but every
test runs inside a transaction that is rolled back at the end.

How it works:
1. Open one connection and BEGIN a transaction.
2. Give the app a session bound to that connection. "create_savepoint" turns the
   app's own commit()/rollback() calls into SAVEPOINTs inside our transaction.
3. After the test: ROLLBACK, so nothing the test wrote is kept.
Run `uv run alembic upgrade head` once before testing (the tables must exist).
"""

import uuid
from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import get_settings
from app.core.database import get_db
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
