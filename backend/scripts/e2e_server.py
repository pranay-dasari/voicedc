"""Database and API server for the Playwright tests, always on `<name>_e2e`.

`e2e_server.py`        create and migrate the database, then serve on port 8010
`e2e_server.py reset`  empty it and load the seed data
"""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import asyncpg  # noqa: E402
import uvicorn  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import URL, make_url  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db import make_engine, make_session_factory  # noqa: E402
from app.models import Base  # noqa: E402
from app.seed.seed_data import parse_pins, seed  # noqa: E402


def e2e_url() -> URL:
    base = make_url(Settings().database_url.get_secret_value())
    return (
        base if str(base.database).endswith("_e2e") else base.set(database=f"{base.database}_e2e")
    )


async def ensure_database(url: URL) -> None:
    connection = await asyncpg.connect(
        host=url.host, port=url.port, user=url.username, password=url.password, database="postgres"
    )
    try:
        if not await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", url.database
        ):
            await connection.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await connection.close()


async def reset() -> None:
    settings = Settings()
    engine = make_engine(settings)
    tables = ", ".join(Base.metadata.tables)
    async with engine.begin() as connection:
        name = str(await connection.scalar(text("SELECT current_database()")))
        if not name.endswith("_e2e"):
            raise SystemExit(f"refusing to empty {name}")
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    assert settings.demo_pins is not None  # noqa: S101 - present in .env.example
    async with make_session_factory(engine)() as session, session.begin():
        await seed(session, parse_pins(settings.demo_pins.get_secret_value()))
    await engine.dispose()


def main() -> None:
    url = e2e_url()
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    if sys.argv[1:] == ["reset"]:
        asyncio.run(reset())
        return
    asyncio.run(ensure_database(url))
    subprocess.run(  # noqa: S603 - fixed command
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True
    )
    asyncio.run(reset())
    uvicorn.run("app.main:create_app", factory=True, host="127.0.0.1", port=8010)


if __name__ == "__main__":
    main()
