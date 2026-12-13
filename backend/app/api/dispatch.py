"""Manual and tap path into the same draft logic the voice tools will use.

No transcript can be sent here, so a commit succeeds only after a recorded tap.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Request

from app.api.deps import Clerk
from app.schemas.requests import CommitRequest, DraftRequest, ProposeRequest
from app.services.dispatch_service import DispatchService, Proposal

router = APIRouter(prefix="/api/dispatch", tags=["dispatch"])


def _service(request: Request) -> DispatchService:
    service: DispatchService = request.app.state.dispatch
    return service


@router.post("/propose")
async def propose(body: ProposeRequest, request: Request, user: Clerk) -> dict[str, Any]:
    return await _service(request).propose(user.user_id, Proposal(**body.model_dump()))


@router.post("/commit")
async def commit(body: CommitRequest, request: Request, user: Clerk) -> dict[str, Any]:
    return await _service(request).commit(
        user.user_id, body.draft_id, body.draft_hash, idempotency_key=body.idempotency_key
    )


@router.post("/{draft_id}/confirm")
async def confirm(
    draft_id: uuid.UUID, body: DraftRequest, request: Request, user: Clerk
) -> dict[str, Any]:
    return await _service(request).confirm_tap(user.user_id, draft_id, body.draft_hash)


@router.post("/{draft_id}/cancel")
async def cancel(draft_id: uuid.UUID, request: Request, user: Clerk) -> dict[str, Any]:
    return await _service(request).cancel(user.user_id, draft_id)
