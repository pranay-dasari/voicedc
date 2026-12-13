"""Small helpers shared by the services."""

from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

BUSINESS_TZ = ZoneInfo("Asia/Kolkata")  # business dates (A12); storage stays UTC


def utcnow() -> datetime:
    return datetime.now(UTC)


def business_today() -> date:
    return utcnow().astimezone(BUSINESS_TZ).date()


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def as_number(value: Decimal) -> int | float:
    """JSON number for a NUMERIC(12,3) value. All arithmetic stays in Decimal."""
    return int(value) if value == value.to_integral_value() else float(value)
