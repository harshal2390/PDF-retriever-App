"""Create the local test user (safe to run again: skips if it exists).

Run from backend/:  uv run python scripts/seed.py
Login:  user1@mail.com / Pass@123   (local development only)
"""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import select

# Let `python scripts/seed.py` import the app package from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import User  # noqa: E402
from app.auth.service import password_hasher  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402

SEED_USERS = [{"name": "User One", "email": "user1@mail.com", "password": "Pass@123"}]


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
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_users())
