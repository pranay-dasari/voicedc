"""Committed business records. `dispatch_lines` is append-only."""

import uuid
from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigPk, CreatedAt, Quantity


class Dispatch(Base):
    __tablename__ = "dispatches"
    __table_args__ = (
        CheckConstraint(
            "source IN ('voice','manual','offline_sync')", name="dispatches_source_check"
        ),
        CheckConstraint(
            "billing_status IN ('to_bill','needs_review','billed')",
            name="dispatches_billing_status_check",
        ),
    )

    id: Mapped[BigPk]
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sales_orders.id"))
    dispatch_date: Mapped[date] = mapped_column(server_default=text("CURRENT_DATE"))
    vehicle_no: Mapped[str | None]
    note: Mapped[str | None]
    recorded_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("voice_sessions.id"))
    source: Mapped[str] = mapped_column(server_default="voice")
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    billing_status: Mapped[str] = mapped_column(server_default="to_bill")
    is_mock: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[CreatedAt]

    lines: Mapped[list["DispatchLine"]] = relationship(passive_deletes=True)


class DispatchLine(Base):
    __tablename__ = "dispatch_lines"
    __table_args__ = (CheckConstraint("qty > 0", name="dispatch_lines_qty_check"),)

    id: Mapped[BigPk]
    dispatch_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("dispatches.id", ondelete="CASCADE")
    )
    order_line_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("order_lines.id"))
    qty: Mapped[Quantity]
    unit: Mapped[str] = mapped_column(server_default="pieces")
