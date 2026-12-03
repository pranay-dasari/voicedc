import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import _ensure_database, run_alembic
from fastapi import FastAPI
from sqlalchemy import Connection, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base


@pytest.fixture
async def scratch_url(database_url: str) -> AsyncIterator[str]:
    base = make_url(database_url)
    url = base.set(database=f"{base.database}_migrations")
    rendered = url.render_as_string(hide_password=False)
    await _ensure_database(rendered)
    yield rendered
    admin = create_async_engine(database_url, isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(text(f'DROP DATABASE "{url.database}" WITH (FORCE)'))
    await admin.dispose()


async def public_tables(url: str) -> set[str]:
    engine = create_async_engine(url)
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        names = {r[0] for r in rows}
    await engine.dispose()
    return names


async def test_migration_up_down_up(scratch_url: str) -> None:
    expected = set(Base.metadata.tables) | {"alembic_version"}
    await asyncio.to_thread(run_alembic, scratch_url, "upgrade", "head")
    assert await public_tables(scratch_url) == expected
    await asyncio.to_thread(run_alembic, scratch_url, "downgrade", "base")
    assert await public_tables(scratch_url) == {"alembic_version"}
    await asyncio.to_thread(run_alembic, scratch_url, "upgrade", "head")
    assert await public_tables(scratch_url) == expected


async def test_models_match_migrated_schema(app: FastAPI) -> None:
    def differences(connection: Connection) -> list[Any]:
        return list(compare_metadata(MigrationContext.configure(connection), Base.metadata))

    async with app.state.engine.connect() as connection:
        assert await connection.run_sync(differences) == []
