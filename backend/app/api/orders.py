import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import User
from app.db import get_session
from app.services import order_service
from app.services.dispatch_service import owned_session
from app.services.phrases import Language

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("/search")
async def search(
    request: Request,
    user: User,
    db: Annotated[AsyncSession, Depends(get_session)],
    order_ref: Annotated[str | None, Query(max_length=40)] = None,
    customer: Annotated[str | None, Query(max_length=100)] = None,
    item: Annotated[str | None, Query(max_length=100)] = None,
    language: Language = "en",
    session_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    if session_id is not None:
        await owned_session(db, session_id, user.user_id)
    async with request.app.state.action_log.timed(session_id, "lookup_order") as entry:
        result = await order_service.lookup(
            db, order_ref=order_ref, customer_name=customer, item_hint=item, language=language
        )
        entry.detail.update(
            order_ref=order_ref,
            customer=customer,
            outcome=result["status"],
            matches=len(result["choices"]),
        )
    return result
