from decimal import Decimal

import pytest
from conftest import TEST_PINS
from helpers import line_for
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Base, Customer, Dispatch, Item, OrderLine, SalesOrder, User
from app.security import verify_pin
from app.seed.seed_data import parse_pins, seed

EXPECTED_COUNTS = {User: 3, Customer: 5, Item: 5, SalesOrder: 5, OrderLine: 5, Dispatch: 1}


async def counts(session: AsyncSession) -> dict[type[Base], int]:
    return {
        model: await session.scalar(select(func.count()).select_from(model)) or 0
        for model in EXPECTED_COUNTS
    }


async def test_seed_counts(seeded: AsyncSession) -> None:
    assert await counts(seeded) == EXPECTED_COUNTS


async def test_seed_matches_spec_table(seeded: AsyncSession) -> None:
    rows = await seeded.execute(
        text(
            "SELECT o.order_no, c.name, o.status, l.ordered_qty, l.dispatched_qty, l.pending_qty "
            "FROM sales_orders o JOIN customers c ON c.id = o.customer_id "
            "JOIN order_lines l ON l.order_id = o.id ORDER BY o.order_no"
        )
    )
    assert [tuple(r) for r in rows] == [
        ("1007", "Shree Metals", "closed", 50, 50, 0),
        ("1011", "Sample Co B", "open", 20, 0, 20),
        ("1019", "Sample Co A", "open", 100, 0, 100),
        ("1024", "ABC Traders", "open", 60, 0, 60),
        ("1031", "ABC Traders", "open", 25, 0, 25),
    ]
    aliases = await seeded.scalar(select(Customer.aliases).where(Customer.name == "ABC Traders"))
    assert aliases == ["ABC", "A B C Traders"]


async def test_dispatched_qty_equals_sum_of_dispatch_lines(seeded: AsyncSession) -> None:
    mismatched = await seeded.scalar(
        text(
            "SELECT count(*) FROM order_lines l WHERE l.dispatched_qty <> "
            "(SELECT coalesce(sum(d.qty), 0) FROM dispatch_lines d WHERE d.order_line_id = l.id)"
        )
    )
    assert mismatched == 0


async def test_seed_idempotent_and_keeps_later_dispatches(seeded: AsyncSession) -> None:
    line = await line_for(seeded, "1024")
    line.dispatched_qty = Decimal(40)
    await seeded.commit()
    await seed(seeded, TEST_PINS)
    await seeded.commit()
    assert await counts(seeded) == EXPECTED_COUNTS
    await seeded.refresh(line)
    assert line.pending_qty == Decimal(20)


async def test_pins_are_hashed(seeded: AsyncSession) -> None:
    stored = (await seeded.scalars(select(User.pin_hash).where(User.name == "clerk"))).one()
    assert "1111" not in stored.split("$")
    assert verify_pin("1111", stored)
    assert not verify_pin("2222", stored)
    assert not verify_pin("1111", "garbage")


def test_missing_pin_is_refused() -> None:
    with pytest.raises(ValueError, match="supervisor"):
        parse_pins("clerk:1111,accounts:2222")
