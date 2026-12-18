"""Request and response shapes for /api/auth.

Pydantic checks every request body before our code runs; a bad body becomes a
422 with a message per field (core/errors.py). Response models decide exactly
which fields leave the server: password_hash is never in them.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    # Upper limit keeps hashing cheap: nobody can send a 1 MB "password" to slow the server.
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: EmailStr
    # No min length here: login must not reveal the password rules of an account.
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    # from_attributes: build this straight from a SQLAlchemy User object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    created_at: datetime


class AuthResponse(BaseModel):
    token: str
    user: UserResponse
