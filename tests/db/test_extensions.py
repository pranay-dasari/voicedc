from fastapi import FastAPI
from sqlalchemy import text


async def test_pg_trgm_installed(app: FastAPI) -> None:
    async with app.state.session_factory() as session:
        found = await session.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'"))
    assert found == 1
