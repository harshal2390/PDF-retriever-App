"""Create the local test user and a demo chat with indexed documents (safe to run again:
skips what already exists).

Run from backend/:  uv run python scripts/seed.py
Login:  user1@mail.com / Pass@123   (local development only)

The demo chat holds the PDFs in scripts/demo_docs/ (placement notes on operating systems,
DBMS, computer networks and OOP, written for this project, D-031). They go through the real
file storage and indexing code, so the chat behaves exactly like one filled from the browser;
scripts/eval_rag.py measures the search on it. Indexing takes about a minute on a GPU and a
few minutes on a CPU.
"""

import asyncio
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

# Let `python scripts/seed.py` import the app package from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import User  # noqa: E402
from app.auth.service import password_hasher  # noqa: E402
from app.chats.models import Chat  # noqa: E402
from app.core import storage  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.documents.ingest import index_document  # noqa: E402
from app.documents.models import Document  # noqa: E402

SEED_USERS = [{"name": "User One", "email": "user1@mail.com", "password": "Pass@123"}]
DEMO_CHAT_TITLE = "Placement notes"
DEMO_DOCS_DIR = Path(__file__).resolve().parent / "demo_docs"


async def seed_users() -> None:
    async with SessionLocal() as db:
        for seed in SEED_USERS:
            if await db.scalar(select(User.id).where(User.email == seed["email"])):
                print(f"exists   {seed['email']}")
                continue
            db.add(
                User(
                    name=seed["name"],
                    email=seed["email"],
                    password_hash=password_hasher.hash(seed["password"]),
                )
            )
            print(f"created  {seed['email']} / {seed['password']}")
        await db.commit()


async def seed_demo_chat() -> None:
    """The first seed user's demo chat, with every PDF of demo_docs/ uploaded and indexed."""
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == SEED_USERS[0]["email"]))
        chat = await db.scalar(select(Chat).where(Chat.user_id == user.id, Chat.title == DEMO_CHAT_TITLE))
        if chat is None:
            # A title other than "New chat" is never replaced by an automatic one.
            chat = Chat(user_id=user.id, title=DEMO_CHAT_TITLE)
            db.add(chat)
            await db.commit()
            print(f"created  chat '{DEMO_CHAT_TITLE}'")
        statuses = dict(
            (
                await db.execute(
                    select(Document.filename, Document.status).where(Document.chat_id == chat.id)
                )
            ).all()
        )
        user_id, chat_id = user.id, chat.id

    for path in sorted(DEMO_DOCS_DIR.glob("*.pdf")):
        if path.name in statuses:
            # A failed one stays failed: delete the chat in the app and run the seed again.
            print(f"exists   {path.name} ({statuses[path.name]})")
            continue

        file_bytes = path.read_bytes()
        document_id = uuid.uuid4()
        storage_path = f"{user_id}/{chat_id}/{document_id}.pdf"  # same layout as browser uploads
        bucket = await storage.get_bucket()
        await bucket.upload(storage_path, file_bytes, {"content-type": "application/pdf"})
        async with SessionLocal() as db:
            db.add(
                Document(
                    id=document_id,
                    chat_id=chat_id,
                    user_id=user_id,
                    filename=path.name,
                    file_type="pdf",
                    size_bytes=len(file_bytes),
                    storage_path=storage_path,
                    status="processing",
                )
            )
            await db.commit()

        print(f"indexing {path.name} ...", flush=True)
        await index_document(document_id, file_bytes)
        async with SessionLocal() as db:
            document = await db.get(Document, document_id)
            detail = (
                f"{document.chunk_count} chunks" if document.status == "ready" else document.error_message
            )
            print(f"{document.status:8} {path.name} ({detail})")


async def main() -> None:
    await seed_users()
    await seed_demo_chat()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
