"""Sign-up and login logic (D-004).

- Passwords are hashed with Argon2id (pwdlib's recommended setting).
- A login gives one JWT access token: {"sub": user id, "exp": expiry}, signed with HS256.
  The server keeps no session; the token itself proves who the user is until it expires.
"""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from app.core.config import get_settings
from app.core.errors import AppError

password_hasher = PasswordHash.recommended()

# Hash of a throwaway password. Login checks an unknown email against it, so an
# unknown email takes as long as a wrong password, and response time can't be
# used to find out which emails have accounts.
DUMMY_PASSWORD_HASH = password_hasher.hash("timing-protection-only")


def create_auth_response(user: User) -> AuthResponse:
    """Sign a JWT for this user and pair it with the public user fields."""
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.jwt_expires_minutes)
    token = jwt.encode({"sub": str(user.id), "exp": expires_at}, settings.jwt_secret, algorithm="HS256")
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


async def register_user(db: AsyncSession, data: RegisterRequest) -> AuthResponse:
    email = data.email.lower()

    existing = await db.scalar(select(User.id).where(User.email == email))
    if existing:
        raise AppError(409, "This email is already registered", fields={"email": "Already registered"})

    user = User(name=data.name.strip(), email=email, password_hash=password_hasher.hash(data.password))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        # Two sign-ups with the same email at the same moment: both passed the check
        # above, the unique index stops the second one.
        await db.rollback()
        raise AppError(
            409, "This email is already registered", fields={"email": "Already registered"}
        ) from None
    await db.refresh(user)  # load created_at, filled by the database

    return create_auth_response(user)


async def login_user(db: AsyncSession, data: LoginRequest) -> AuthResponse:
    user = await db.scalar(select(User).where(User.email == data.email.lower()))

    # Always run one hash check (real or dummy) so both failure cases take the same time,
    # and always answer with the same message.
    password_ok = password_hasher.verify(data.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if not user or not password_ok:
        raise AppError(401, "Invalid email or password")

    return create_auth_response(user)
