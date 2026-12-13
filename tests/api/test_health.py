from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


async def test_health_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_db_ok(client: AsyncClient) -> None:
    response = await client.get("/health/db")
    assert response.status_code == 200
    head = ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_current_head()
    assert response.json() == {"db": "ok", "migration": head}


async def test_health_db_down_returns_safe_503() -> None:
    secret = "not-a-real-password"  # noqa: S105
    app = create_app(
        Settings(
            database_url=f"postgresql+asyncpg://nobody:{secret}@127.0.0.1:1/none",
        )
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/health/db")
    await app.state.engine.dispose()
    assert response.status_code == 503
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "db_unavailable"
    assert secret not in response.text


async def test_unknown_route_404_shape(client: AsyncClient) -> None:
    response = await client.get("/no/such/route")
    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "Not Found"}


async def test_error_handler_hides_internals(app: FastAPI, client: AsyncClient) -> None:
    async def boom() -> None:
        raise RuntimeError("super-secret-internal-detail")

    app.add_api_route("/boom", boom)
    response = await client.get("/boom", headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 500
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "internal_error"
    for leaked in ("super-secret", "RuntimeError", "Traceback"):
        assert leaked not in response.text
    # The browser must be able to read the error body.
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_cors_rejects_unlisted_origin(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers
