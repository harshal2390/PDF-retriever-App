"""Register, login and /me: happy paths and every expected failure."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from httpx import AsyncClient

from app.core.config import get_settings


def random_email() -> str:
    return f"test-{uuid.uuid4().hex[:10]}@mail.com"


# ---------- register ----------


async def test_register_creates_account_and_returns_token(client: AsyncClient):
    email = random_email()
    response = await client.post(
        "/api/auth/register", json={"name": "Asha", "email": email, "password": "Pass@123"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["token"]
    assert body["user"]["email"] == email
    assert body["user"]["name"] == "Asha"
    assert "password_hash" not in body["user"]


async def test_register_stores_email_lower_case(client: AsyncClient):
    email = random_email()
    response = await client.post(
        "/api/auth/register", json={"name": "Asha", "email": email.upper(), "password": "Pass@123"}
    )

    assert response.status_code == 201
    assert response.json()["user"]["email"] == email


async def test_register_duplicate_email_returns_409(client: AsyncClient, registered_user: dict):
    response = await client.post(
        "/api/auth/register",
        json={"name": "Other", "email": registered_user["email"].upper(), "password": "Pass@123"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "This email is already registered"
    assert "email" in response.json()["fields"]


async def test_register_invalid_body_returns_422_with_field_errors(client: AsyncClient):
    response = await client.post(
        "/api/auth/register", json={"name": "", "email": "not-an-email", "password": "short"}
    )

    assert response.status_code == 422
    fields = response.json()["fields"]
    assert set(fields) == {"name", "email", "password"}


# ---------- login ----------


async def test_login_returns_token(client: AsyncClient, registered_user: dict):
    response = await client.post(
        "/api/auth/login",
        json={"email": registered_user["email"].upper(), "password": registered_user["password"]},
    )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == registered_user["email"]


async def test_login_wrong_password_and_unknown_email_look_the_same(
    client: AsyncClient, registered_user: dict
):
    wrong_password = await client.post(
        "/api/auth/login", json={"email": registered_user["email"], "password": "Wrong@123"}
    )
    unknown_email = await client.post(
        "/api/auth/login", json={"email": random_email(), "password": "Pass@123"}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == {"detail": "Invalid email or password"}


# ---------- /me ----------


async def test_me_returns_current_user(client: AsyncClient, registered_user: dict):
    response = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {registered_user['token']}"}
    )

    assert response.status_code == 200
    assert response.json()["email"] == registered_user["email"]


async def test_me_without_token_returns_401(client: AsyncClient):
    response = await client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_with_bad_token_returns_401(client: AsyncClient):
    response = await client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401


async def test_me_with_expired_token_returns_401(client: AsyncClient, registered_user: dict):
    expired = jwt.encode(
        {"sub": registered_user["user"]["id"], "exp": datetime.now(UTC) - timedelta(minutes=1)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Your session has expired. Please log in again"


async def test_me_with_token_of_deleted_user_returns_401(client: AsyncClient):
    # Correctly signed, but no such user (e.g. the account was deleted).
    token = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": datetime.now(UTC) + timedelta(minutes=5)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
