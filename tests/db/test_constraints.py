"""The database itself must reject bad states, whatever the application does."""

from decimal import Decimal

import pytest
from helpers import clerk_id, line_for
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dispatch, DispatchLine, SalesOrder


async def test_pending_generated(seeded: AsyncSession) -> None:
    line = await line_for(seeded, "1024")
    assert line.pending_qty == Decimal(60)
    await seeded.execute(
        text("UPDATE order_lines SET dispatched_qty = 40 WHERE id = :id"), {"id": line.id}
    )
    await seeded.refresh(line)
    assert line.pending_qty == Decimal(20)
    assert line.ordered_qty == Decimal(60)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE order_lines SET pending_qty = 999",
        "INSERT INTO order_lines (order_id, item_id, ordered_qty, pending_qty) "
        "SELECT order_id, item_id, 10, 999 FROM order_lines LIMIT 1",
    ],
)
async def test_pending_is_generated_not_stored_input(seeded: AsyncSession, statement: str) -> None:
    with pytest.raises(DBAPIError, match="pending_qty"):
        await seeded.execute(text(statement))


async def test_no_over_dispatch_constraint(seeded: AsyncSession) -> None:
    line = await line_for(seeded, "1011")
    with pytest.raises(IntegrityError, match="no_over_dispatch"):
        await seeded.execute(
            text("UPDATE order_lines SET dispatched_qty = 40 WHERE id = :id"), {"id": line.id}
        )


@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        ("UPDATE order_lines SET dispatched_qty = -1", "order_lines_dispatched_qty_check"),
        (
            "INSERT INTO order_lines (order_id, item_id, ordered_qty) "
            "SELECT order_id, item_id, -5 FROM order_lines LIMIT 1",
            # A negative order also breaks dispatched <= ordered; either may fire first.
            "order_lines_ordered_qty_check|no_over_dispatch",
        ),
        (
            "INSERT INTO dispatch_lines (dispatch_id, order_line_id, qty) "
            "SELECT dispatch_id, order_line_id, 0 FROM dispatch_lines LIMIT 1",
            "dispatch_lines_qty_check",
        ),
    ],
)
async def test_negative_qty_rejected(seeded: AsyncSession, statement: str, constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        await seeded.execute(text(statement))


async def test_order_no_unique(seeded: AsyncSession) -> None:
    existing = (await seeded.scalars(select(SalesOrder).where(SalesOrder.order_no == "1024"))).one()
    seeded.add(
        SalesOrder(
            order_no="1024", customer_id=existing.customer_id, order_date=existing.order_date
        )
    )
    with pytest.raises(IntegrityError, match="sales_orders_order_no_key"):
        await seeded.flush()


async def test_idempotency_key_unique(seeded: AsyncSession) -> None:
    line = await line_for(seeded, "1024")
    user = await clerk_id(seeded)
    seeded.add(Dispatch(order_id=line.order_id, recorded_by=user, idempotency_key="same-key"))
    await seeded.flush()
    seeded.add(Dispatch(order_id=line.order_id, recorded_by=user, idempotency_key="same-key"))
    with pytest.raises(IntegrityError, match="dispatches_idempotency_key_key"):
        await seeded.flush()


async def test_ordered_qty_cannot_change_through_orm(seeded: AsyncSession) -> None:
    line = await line_for(seeded, "1024")
    line.ordered_qty = Decimal(61)
    with pytest.raises(ValueError, match="immutable"):
        await seeded.flush()


async def test_deleting_dispatch_removes_its_lines(seeded: AsyncSession) -> None:
    await seeded.execute(text("DELETE FROM dispatches"))
    assert await seeded.scalar(select(DispatchLine.id)) is None


async def test_order_line_with_history_cannot_be_deleted(seeded: AsyncSession) -> None:
    line = await line_for(seeded, "1007")
    with pytest.raises(IntegrityError, match="dispatch_lines_order_line_id_fkey"):
        await seeded.execute(text("DELETE FROM order_lines WHERE id = :id"), {"id": line.id})
