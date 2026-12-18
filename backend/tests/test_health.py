"""GET /api/health and the shared error format."""

from httpx import AsyncClient


async def test_health_reports_database_up(client: AsyncClient):
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


async def test_unknown_route_uses_standard_error_shape(client: AsyncClient):
    response = await client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
