"""Users, master data and sales orders (IMPLEMENTATION_PROMPT.md 4.4)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    ForeignKey,
    Index,
    Text,
    event,
    inspect,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigPk, CreatedAt, Quantity


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('clerk','accounts','supervisor')", name="users_role_check"),
    )

    id: Mapped[BigPk]
    name: Mapped[str]
    role: Mapped[str]
    pin_hash: Mapped[str]
    created_at: Mapped[CreatedAt]


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        Index(
            "customers_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[BigPk]
    name: Mapped[str]
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    phone: Mapped[str | None]
    created_at: Mapped[CreatedAt]


class Item(Base):
    __tablename__ = "items"

    id: Mapped[BigPk]
    sku: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    unit: Mapped[str] = mapped_column(server_default="pieces")


class SalesOrder(Base):
    __tablename__ = "sales_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open','part_dispatched','closed','cancelled')",
            name="sales_orders_status_check",
        ),
    )

    id: Mapped[BigPk]
    order_no: Mapped[str] = mapped_column(unique=True)
    customer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("customers.id"))
    order_date: Mapped[date]
    status: Mapped[str] = mapped_column(server_default="open")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(
        server_default=text("now()"), onupdate=text("now()")
    )

    customer: Mapped[Customer] = relationship()
    lines: Mapped[list["OrderLine"]] = relationship(back_populates="order", passive_deletes=True)


class OrderLine(Base):
    """`ordered_qty` is written once. `pending_qty` is computed by PostgreSQL only."""

    __tablename__ = "order_lines"
    __table_args__ = (
        CheckConstraint("ordered_qty > 0", name="order_lines_ordered_qty_check"),
        CheckConstraint("dispatched_qty >= 0", name="order_lines_dispatched_qty_check"),
        CheckConstraint("dispatched_qty <= ordered_qty", name="no_over_dispatch"),
    )

    id: Mapped[BigPk]
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sales_orders.id", ondelete="CASCADE")
    )
    item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("items.id"))
    ordered_qty: Mapped[Quantity]
    dispatched_qty: Mapped[Quantity] = mapped_column(server_default=text("0"))
    unit: Mapped[str] = mapped_column(server_default="pieces")
    pending_qty: Mapped[Quantity] = mapped_column(
        Computed("ordered_qty - dispatched_qty", persisted=True), nullable=True
    )

    order: Mapped[SalesOrder] = relationship(back_populates="lines")
    item: Mapped[Item] = relationship()


@event.listens_for(OrderLine, "before_update")
def _ordered_qty_is_immutable(_: Any, __: Any, line: OrderLine) -> None:
    # Guards ORM writes only. The schema in 4.4 has no database-level immutability rule.
    if inspect(line).attrs.ordered_qty.history.has_changes():
        raise ValueError("order_lines.ordered_qty is immutable")
