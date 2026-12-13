import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Clerk, User
from app.db import get_session
from app.errors import ApiError
from app.models import AgentAction, VoiceSession
from app.schemas.requests import SessionRequest
from app.services.common import iso

router = APIRouter(prefix="/api/sessions", tags=["sessions"])
Db = Annotated[AsyncSession, Depends(get_session)]


@router.post("")
async def create_session(
    body: SessionRequest, request: Request, user: Clerk, db: Db
) -> dict[str, str]:
    mode = request.app.state.settings.gemini_mode
    session_id = uuid.uuid4()
    db.add(
        VoiceSession(
            id=session_id,
            user_id=user.user_id,
            mode=mode,
            language_hint=body.language_hint or "auto",
        )
    )
    await db.commit()
    return {"session_id": str(session_id), "mode": mode}


@router.get("/{session_id}/actions")
async def session_actions(session_id: uuid.UUID, user: User, db: Db) -> dict[str, Any]:
    owner = await db.scalar(select(VoiceSession.user_id).where(VoiceSession.id == session_id))
    if owner is None or (user.role == "clerk" and owner != user.user_id):
        raise ApiError(404, "session_not_found", "Session not found.")
    rows = await db.scalars(
        select(AgentAction).where(AgentAction.session_id == session_id).order_by(AgentAction.seq)
    )
    return {
        "session_id": str(session_id),
        "actions": [
            {
                "seq": a.seq,
                "actor": a.actor,
                "action": a.action,
                "detail": a.detail,
                "latency_ms": a.latency_ms,
                "is_mock": a.is_mock,
                "at": iso(a.created_at),
            }
            for a in rows
        ],
    }
