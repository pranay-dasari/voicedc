from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import ApiError
from app.models import User
from app.schemas.requests import LoginRequest
from app.security import hash_pin, verify_pin
from app.services.auth import Identity, issue_token

router = APIRouter(prefix="/auth", tags=["auth"])

# Verified against when the user does not exist, so both failures take similar time.
_NO_SUCH_USER = hash_pin("no-such-user")


@router.post("/demo-login")
async def demo_login(
    body: LoginRequest, request: Request, db: Annotated[AsyncSession, Depends(get_session)]
) -> dict[str, str]:
    user = (await db.scalars(select(User).where(User.name == body.name))).first()
    if not verify_pin(body.pin, user.pin_hash if user else _NO_SUCH_USER) or user is None:
        raise ApiError(401, "invalid_credentials", "Name or PIN is wrong.")
    identity = Identity(user.id, user.name, user.role)
    return {
        "token": issue_token(identity, request.app.state.settings),
        "name": user.name,
        "role": user.role,
    }
