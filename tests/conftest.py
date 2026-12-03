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
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession
from support import World

from app.config import Settings
from app.main import create_app
from app.models import Base
from app.seed.seed_data import parse_pins, seed

BACKEND = Path(__file__).resolve().parent.parent / "backend"
ORIGIN = "http://localhost:5173"
TEST_PINS = parse_pins("clerk:1111,accounts:2222,supervisor:3333")


def run_alembic(url: str, *args: str) -> None:
    subprocess.run(  # noqa: S603 - fixed command
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )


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
    run_alembic(url, "upgrade", "head")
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


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    """A session whose work, including commits, is rolled back after the test."""
    async with app.state.engine.connect() as connection:
        transaction = await connection.begin()
        async with AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as db:
            yield db
        await transaction.rollback()


@pytest.fixture
async def seeded(session: AsyncSession) -> AsyncSession:
    await seed(session, TEST_PINS)
    await session.commit()
    return session


async def _empty(app: FastAPI) -> None:
    tables = ", ".join(Base.metadata.tables)
    async with app.state.engine.begin() as connection:
        name = await connection.scalar(text("SELECT current_database()"))
        assert str(name).endswith("_test"), f"refusing to truncate {name}"
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def world(app: FastAPI) -> AsyncIterator[World]:
    """Seeded data with real commits, for code that manages its own transactions."""
    await _empty(app)
    async with app.state.session_factory() as db, db.begin():
        await seed(db, TEST_PINS)
    built = World(app, user_id=0)
    built.user_id = await built.user("clerk")
    yield built
    await _empty(app)


@pytest.fixture
async def clerk_client(world: World, client: AsyncClient) -> AsyncClient:
    response = await client.post("/auth/demo-login", json={"name": "clerk", "pin": "1111"})
    client.headers["Authorization"] = f"Bearer {response.json()['token']}"
    return client
