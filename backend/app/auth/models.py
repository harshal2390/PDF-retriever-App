"""The `users` table."""

import uuid

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    # Always stored lower-case (the service does it), so "A@x.com" and "a@x.com"
    # can't become two accounts; the unique index enforces it.
    email: Mapped[str] = mapped_column(String(254), unique=True)
    # Argon2id hash; the plain password is never stored. Never returned by the API
    # (the response schemas don't include it).
    password_hash: Mapped[str] = mapped_column(String(255))
