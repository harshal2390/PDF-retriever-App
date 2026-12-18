"""`get_current_user`: the dependency every protected route uses.

Usage in a route:  `def my_route(user: CurrentUser): ...`
It reads "Authorization: Bearer <token>", verifies the JWT signature and expiry,
then loads the user from the database. The DB read means a deleted user is
blocked at once, even if their token hasn't expired yet. Any failure → 401,
and the frontend logs the user out.
"""

import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.models import User
from app.core.config import get_settings
from app.core.database import DbSession
from app.core.errors import AppError

# auto_error=False: we raise our own 401 in the standard error format.
# HTTPBearer also adds the "Authorize" button to the /docs page.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise AppError(401, "Please log in to continue")

    try:
        payload = jwt.decode(
            credentials.credentials,
            get_settings().jwt_secret,
            algorithms=["HS256"],  # fixed list: never trust the algorithm named in the token
            options={"require": ["exp", "sub"]},
        )
        user_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise AppError(401, "Your session has expired. Please log in again") from None
    except (jwt.InvalidTokenError, ValueError):
        raise AppError(401, "Please log in to continue") from None

    user = await db.get(User, user_id)
    if user is None:
        raise AppError(401, "Please log in to continue")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
