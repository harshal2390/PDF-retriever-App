"""HTTP endpoint for /api/dashboard. No logic here: the route calls the service."""

from fastapi import APIRouter

from app.auth.dependencies import CurrentUser
from app.core.database import DbSession
from app.dashboard import service
from app.dashboard.schemas import DashboardResponse

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
async def get_dashboard(user: CurrentUser, db: DbSession) -> DashboardResponse:
    """My counts, question activity, most used documents, documents needing attention, and my
    latest chats and documents."""
    return await service.get_dashboard(db, user)
