"""Demo seed data (IMPLEMENTATION_PROMPT.md Phase 2).

Idempotent: only missing rows are inserted. Existing orders are never modified, so
re-running the seed does not undo dispatches recorded since.
"""

import asyncio
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import make_engine, make_session_factory
from app.models import Customer, Dispatch, DispatchLine, Item, OrderLine, SalesOrder, User
from app.security import hash_pin

CUSTOMERS: dict[str, list[str]] = {
    "ABC Traders": ["ABC", "A B C Traders"],
    "Sample Co A": [],
    "Sample Co B": [],
    "Shree Metals": [],
    "Shree Metal Works": [],  # deliberate near-duplicate name
}

# sku -> name. Only the two ABC Traders items are named by the spec; the rest are samples.
ITEMS: dict[str, str] = {
    "M8-FLANGE-BOLT": "M8 Flange Bolt",
    "M10-HEX-NUT": "M10 Hex Nut",
    "SAMPLE-WASHER": "Sample Washer",
    "SAMPLE-BRACKET": "Sample Bracket",
    "SAMPLE-CLAMP": "Sample Clamp",
}

# order_no, customer, sku, ordered, already dispatched, order date
ORDERS: tuple[tuple[str, str, str, int, int, date], ...] = (
    ("1024", "ABC Traders", "M8-FLANGE-BOLT", 60, 0, date(2026, 11, 24)),
    ("1031", "ABC Traders", "M10-HEX-NUT", 25, 0, date(2026, 11, 28)),
    ("1019", "Sample Co A", "SAMPLE-WASHER", 100, 0, date(2026, 11, 20)),
    ("1011", "Sample Co B", "SAMPLE-BRACKET", 20, 0, date(2026, 11, 16)),
    ("1007", "Shree Metals", "SAMPLE-CLAMP", 50, 50, date(2026, 11, 10)),
)

ROLES = ("clerk", "accounts", "supervisor")


def parse_pins(raw: str) -> dict[str, str]:
    pins = dict(
        (name.strip(), pin.strip())
        for name, _, pin in (part.partition(":") for part in raw.split(","))
    )
    missing = [role for role in ROLES if not pins.get(role)]
    if missing:
        raise ValueError(f"DEMO_PINS has no PIN for: {', '.join(missing)}")
    return pins


async def seed(session: AsyncSession, pins: dict[str, str]) -> None:
    """Insert missing seed rows. The caller commits."""
    users: dict[str, User] = {}
    for role in ROLES:
        user = await session.scalar(select(User).where(User.name == role))
        if user is None:
            user = User(name=role, role=role, pin_hash=hash_pin(pins[role]))
            session.add(user)
        users[role] = user

    customers: dict[str, Customer] = {}
    for name, aliases in CUSTOMERS.items():
        customer = await session.scalar(select(Customer).where(Customer.name == name))
        if customer is None:
            customer = Customer(name=name, aliases=aliases)
            session.add(customer)
        customers[name] = customer

    items: dict[str, Item] = {}
    for sku, name in ITEMS.items():
        item = await session.scalar(select(Item).where(Item.sku == sku))
        if item is None:
            item = Item(sku=sku, name=name)
            session.add(item)
        items[sku] = item
    await session.flush()

    for order_no, customer_name, sku, ordered, dispatched, ordered_on in ORDERS:
        if await session.scalar(select(SalesOrder.id).where(SalesOrder.order_no == order_no)):
            continue
        order = SalesOrder(
            order_no=order_no,
            customer_id=customers[customer_name].id,
            order_date=ordered_on,
            status="closed" if dispatched == ordered else "open",
        )
        line = OrderLine(
            order=order,
            item_id=items[sku].id,
            ordered_qty=Decimal(ordered),
            dispatched_qty=Decimal(dispatched),
        )
        session.add_all([order, line])
        await session.flush()
        if dispatched:
            # History behind dispatched_qty, so it always equals the sum of dispatch lines.
            # Marked billed so it never shows up as work for accounts.
            session.add(
                Dispatch(
                    order_id=order.id,
                    dispatch_date=ordered_on,
                    note="Seed history",
                    recorded_by=users["clerk"].id,
                    source="manual",
                    idempotency_key=f"seed-{order_no}",
                    billing_status="billed",
                    lines=[DispatchLine(order_line_id=line.id, qty=Decimal(dispatched))],
                )
            )
    await session.flush()


async def main() -> None:
    settings = get_settings()
    if settings.demo_pins is None:
        raise SystemExit("DEMO_PINS is not set. Copy it from backend/.env.example into .env.")
    pins = parse_pins(settings.demo_pins.get_secret_value())
    engine = make_engine(settings)
    async with make_session_factory(engine)() as session, session.begin():
        await seed(session, pins)
    await engine.dispose()
    print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(main())
