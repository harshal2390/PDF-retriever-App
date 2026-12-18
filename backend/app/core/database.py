"""Database connection: the async engine, the base class for all tables,
and the `get_db` dependency that gives each request its own session.
"""

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import DateTime, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings

# One engine (connection pool) for the whole app.
# pool_pre_ping checks a pooled connection is still alive before using it,
# so a restarted Postgres doesn't cause random errors.
engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)

# expire_on_commit=False: objects stay readable after commit, so a route can
# commit and then return the object without another query.
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Parent of every table (Alembic reads Base.metadata to build migrations)."""


class TimestampMixin:
    """Adds created_at / updated_at to a table. The database fills both,
    so the times come from one clock (Postgres), not from each server."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, closed when the request ends.

    Services call `await db.commit()` themselves when they change data; anything
    not committed is rolled back when the session closes.
    """
    async with SessionLocal() as session:
        yield session


# Shortcut for route parameters:  `async def route(db: DbSession): ...`
DbSession = Annotated[AsyncSession, Depends(get_db)]
