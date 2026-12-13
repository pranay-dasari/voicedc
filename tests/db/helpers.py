from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OrderLine, SalesOrder, User


async def line_for(session: AsyncSession, order_no: str) -> OrderLine:
    query = select(OrderLine).join(SalesOrder).where(SalesOrder.order_no == order_no)
    return (await session.scalars(query)).one()


async def clerk_id(session: AsyncSession) -> int:
    return (await session.scalars(select(User.id).where(User.name == "clerk"))).one()
