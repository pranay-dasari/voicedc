"""Order lookup: exact number, then near-miss number, then customer name or alias.

Only an exact match is ever selected automatically. Anything approximate is offered as a
choice for the clerk, so a misheard number cannot silently pick another order.
"""

import unicodedata
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Item, OrderLine, SalesOrder
from app.services import phrases
from app.services.common import as_number

CUSTOMER_SIMILARITY = 0.45
MAX_CHOICES = 5

Row = tuple[OrderLine, SalesOrder, Customer, Item]

_CUSTOMER_FUZZY = text(
    "SELECT c.id FROM customers c WHERE greatest(similarity(c.name, :q), "
    "coalesce((SELECT max(similarity(a, :q)) FROM unnest(c.aliases) a), 0)) >= :threshold"
)


def normalise_ref(order_ref: str | None) -> str:
    """ "order #10 24" -> "1024". Digits in any script become ASCII digits."""
    if not order_ref:
        return ""
    digits = "".join(str(unicodedata.digit(c)) for c in order_ref if c.isdigit())
    return digits or order_ref.strip()


def one_edit_apart(a: str, b: str) -> bool:
    """One substitution, insertion, deletion or swap of neighbours."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        swapped = (
            len(diff) == 2
            and diff[1] == diff[0] + 1
            and a[diff[0]] == b[diff[1]]
            and a[diff[1]] == b[diff[0]]
        )
        return len(diff) == 1 or swapped
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


async def match_customers(db: AsyncSession, name: str) -> tuple[set[int], bool]:
    """Customer ids for a spoken name, and whether the match was exact (name or alias)."""
    wanted = " ".join(name.split()).casefold()
    everyone = (await db.execute(select(Customer.id, Customer.name, Customer.aliases))).all()
    exact = {
        row.id
        for row in everyone
        if wanted in {row.name.casefold(), *(a.casefold() for a in row.aliases)}
    }
    if exact:
        return exact, True
    rows = await db.execute(_CUSTOMER_FUZZY, {"q": wanted, "threshold": CUSTOMER_SIMILARITY})
    return {r[0] for r in rows}, False


async def _rows(db: AsyncSession, *conditions: Any) -> list[Row]:
    query = (
        select(OrderLine, SalesOrder, Customer, Item)
        .join(SalesOrder, SalesOrder.id == OrderLine.order_id)
        .join(Customer, Customer.id == SalesOrder.customer_id)
        .join(Item, Item.id == OrderLine.item_id)
        .where(*conditions)
        .order_by(SalesOrder.order_no, OrderLine.id)
    )
    return [(r[0], r[1], r[2], r[3]) for r in (await db.execute(query)).all()]


def _open(rows: Sequence[Row]) -> list[Row]:
    return [r for r in rows if r[1].status != "cancelled" and r[0].pending_qty > 0]


def _narrow(rows: list[Row], item_hint: str | None) -> list[Row]:
    if not item_hint:
        return rows
    hint = item_hint.casefold()
    narrowed = [r for r in rows if hint in r[3].name.casefold() or hint in r[3].sku.casefold()]
    return narrowed or rows


def _choice(n: int, row: Row) -> dict[str, Any]:
    line, order, customer, item = row
    return {
        "n": n,
        "order_line_id": line.id,
        "order_no": order.order_no,
        "customer": customer.name,
        "item": item.name,
        "ordered_qty": as_number(line.ordered_qty),
        "pending_qty": as_number(line.pending_qty),
        "unit": line.unit,
    }


def _result(
    status: str, read_back: str, rows: Sequence[Row] = (), reason: str | None = None
) -> dict[str, Any]:
    return {
        "status": status,
        "reason": reason,
        "choices": [_choice(n, r) for n, r in enumerate(rows, start=1)],
        "read_back": read_back,
    }


def _offer(language: str, rows: list[Row], reason: str) -> dict[str, Any]:
    shown = rows[:MAX_CHOICES]
    listed = phrases.list_choices(
        language, [(o.order_no, c.name, line.pending_qty) for line, o, c, _ in shown]
    )
    if reason == "multiple_matches":
        sentence = phrases.say(language, "ambiguous", count=len(shown), choices=listed)
    else:
        sentence = phrases.say(language, "suggest", choices=listed)
    return _result("ambiguous", sentence, shown, reason)


def _resolve(language: str, rows: list[Row], approximate: str | None) -> dict[str, Any]:
    if approximate:
        return _offer(language, rows, approximate)
    if len(rows) == 1:
        order, customer = rows[0][1], rows[0][2]
        found = phrases.say(language, "kept_order", order=order.order_no)
        return _result("found", f"{found} {customer.name}.", rows)
    return _offer(language, rows, "multiple_matches")


def _closed(language: str, order: SalesOrder) -> dict[str, Any]:
    key = "order_cancelled" if order.status == "cancelled" else "nothing_pending"
    return _result("nothing_pending", phrases.say(language, key, order=order.order_no), reason=key)


async def lookup(
    db: AsyncSession,
    *,
    order_ref: str | None = None,
    customer_name: str | None = None,
    item_hint: str | None = None,
    language: str = "en",
) -> dict[str, Any]:
    ref = normalise_ref(order_ref)
    name = (customer_name or "").strip()
    if not ref and not name:
        return _result("not_found", phrases.say(language, "need_search"), reason="need_search")

    customers, exact_name = await match_customers(db, name) if name else (set(), False)

    if ref:
        exact = await _rows(db, SalesOrder.order_no == ref)
        if exact:
            lines = _open(exact)
            if not lines:
                return _closed(language, exact[0][1])
            mismatch = bool(name) and exact[0][2].id not in customers
            return _resolve(
                language, _narrow(lines, item_hint), "customer_mismatch" if mismatch else None
            )
        near = [
            r
            for r in _open(await _rows(db))
            if one_edit_apart(ref, r[1].order_no) and (not name or r[2].id in customers)
        ]
        if near:
            return _offer(language, near, "similar_order_number")

    if customers:
        theirs = await _rows(db, Customer.id.in_(customers))
        lines = _narrow(_open(theirs), item_hint)
        if lines:
            approximate = None
            if ref:
                approximate = "order_number_not_found"
            elif not exact_name:
                approximate = "similar_customer"
            return _resolve(language, lines, approximate)
        if exact_name and not ref and len({r[1].id for r in theirs}) == 1:
            return _closed(language, theirs[0][1])

    return _result("not_found", phrases.say(language, "not_found"), reason="not_found")
