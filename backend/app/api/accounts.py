"""Recorded dispatches. Phase 4 needs the history list; filters, the unbilled view and the
detail route arrive in Phase 7."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import User
from app.db import get_session
from app.models import Customer, Dispatch, DispatchLine, Item, OrderLine, SalesOrder
from app.services.common import as_number, iso

router = APIRouter(prefix="/api/dispatches", tags=["dispatches"])
HISTORY_LIMIT = 100


@router.get("")
async def history(user: User, db: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    """Newest first. A clerk sees only what they recorded."""
    query = (
        select(Dispatch, DispatchLine, SalesOrder.order_no, Customer.name, Item.name)
        .join(DispatchLine, DispatchLine.dispatch_id == Dispatch.id)
        .join(OrderLine, OrderLine.id == DispatchLine.order_line_id)
        .join(SalesOrder, SalesOrder.id == Dispatch.order_id)
        .join(Customer, Customer.id == SalesOrder.customer_id)
        .join(Item, Item.id == OrderLine.item_id)
        .order_by(Dispatch.created_at.desc(), Dispatch.id.desc())
        .limit(HISTORY_LIMIT)
    )
    if user.role == "clerk":
        query = query.where(Dispatch.recorded_by == user.user_id)
    return {
        "dispatches": [
            {
                "id": dispatch.id,
                "order_no": order_no,
                "customer": customer,
                "item": item,
                "qty": as_number(line.qty),
                "unit": line.unit,
                "dispatch_date": dispatch.dispatch_date.isoformat(),
                "note": dispatch.note,
                "billing_status": dispatch.billing_status,
                "source": dispatch.source,
                "is_mock": dispatch.is_mock,
                "recorded_at": iso(dispatch.created_at),
            }
            for dispatch, line, order_no, customer, item in (await db.execute(query)).all()
        ]
    }
