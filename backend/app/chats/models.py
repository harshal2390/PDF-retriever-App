"""The `chats` and `messages` tables.

A chat belongs to one user; its documents (documents/models.py) and messages
belong to it. Deleting a chat deletes all of them through ON DELETE CASCADE
in the database, so no orphan rows are left even if code forgets a step.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin


class Chat(TimestampMixin, Base):
    __tablename__ = "chats"
    # The sidebar lists a user's chats by latest activity.
    __table_args__ = (Index("ix_chats_user_id_updated_at", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Replaced by an automatic short title after the first answer (Slice 3).
    title: Mapped[str] = mapped_column(String(200), server_default="New chat")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        # Messages are always read per chat, oldest first.
        Index("ix_messages_chat_id_created_at", "chat_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    chat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    # Snapshot of the citations shown with an answer ([] for user messages).
    # Kept as JSON on purpose: the answer must stay readable even after the
    # cited document is deleted.
    sources: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
