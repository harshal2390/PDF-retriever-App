"""HTTP endpoints for /api/auth. No logic here: each route calls the service."""

from fastapi import APIRouter, status

from app.auth import service
from app.auth.dependencies import CurrentUser
from app.auth.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from app.core.database import DbSession

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, db: DbSession) -> AuthResponse:
    """Create an account and log in right away (201). 409 if the email is taken."""
    return await service.register_user(db, data)


@router.post("/login")
async def login(data: LoginRequest, db: DbSession) -> AuthResponse:
    """Log in. 401 "Invalid email or password" for both unknown email and wrong password."""
    return await service.login_user(db, data)


@router.get("/me")
async def get_me(user: CurrentUser) -> UserResponse:
    """The logged-in user. The frontend calls it on start-up to check the stored token."""
    return UserResponse.model_validate(user)
