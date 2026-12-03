"""Declarative base and shared column types."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from sqlalchemy import BigInteger, DateTime, Numeric, Text, text
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, datetime: DateTime(timezone=True)}


BigPk = Annotated[int, mapped_column(BigInteger, primary_key=True)]
Quantity = Annotated[Decimal, mapped_column(Numeric(12, 3))]
CreatedAt = Annotated[datetime, mapped_column(server_default=text("now()"))]
