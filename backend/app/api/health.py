"""Liveness and database health."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import ApiError

router = APIRouter(tags=["health"])
logger = logging.getLogger("voicedc")


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class DbHealth(BaseModel):
    db: Literal["ok"] = "ok"
    migration: str


@router.get("/health")
async def health() -> Health:
    return Health()


@router.get("/health/db")
async def health_db(session: Annotated[AsyncSession, Depends(get_session)]) -> DbHealth:
    try:
        revision = await session.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception as exc:  # driver, network and SQL errors all mean "not usable"
        reason = str(exc).splitlines()[0] if str(exc) else ""
        logger.error("Database health check failed: %s: %s", type(exc).__name__, reason)
        raise ApiError(503, "db_unavailable", "Database is unavailable or not migrated.") from exc
    if revision is None:
        raise ApiError(503, "db_not_migrated", "Database has no migration applied.")
    return DbHealth(migration=str(revision))
