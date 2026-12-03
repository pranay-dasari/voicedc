"""Shared fixtures. Tests use their own database, `<name>_test`, never the dev one."""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url

from app.config import Settings
from app.main import create_app

BACKEND = Path(__file__).resolve().parent.parent / "backend"
ORIGIN = "http://localhost:5173"


async def _ensure_database(url: str) -> None:
    parsed = make_url(url)
    connection = await asyncpg.connect(
        host=parsed.host,
        port=parsed.port,
        user=parsed.username,
        password=parsed.password,
        database="postgres",
    )
    try:
        name = parsed.database
        if not await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name):
            await connection.execute(f'CREATE DATABASE "{name}"')
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def database_url() -> str:
    base = make_url(Settings().database_url.get_secret_value())
    url = base.set(database=f"{base.database}_test").render_as_string(hide_password=False)
    asyncio.run(_ensure_database(url))
    subprocess.run(  # noqa: S603 - fixed command
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )
    return url


def build_app(database_url: str) -> FastAPI:
    return create_app(
        Settings(
            database_url=database_url,
            allowed_origins=ORIGIN,
        )
    )


@pytest.fixture
async def app(database_url: str) -> AsyncIterator[FastAPI]:
    application = build_app(database_url)
    yield application
    await application.state.engine.dispose()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
