"""Request bodies. Unknown fields are rejected, so nothing can smuggle in a claim such as
"confirmed": true. Responses are the plain dicts the services (and later the tools) return."""

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.services.phrases import Language


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginRequest(Request):
    name: str = Field(min_length=1, max_length=50)
    pin: str = Field(min_length=1, max_length=20)


class SessionRequest(Request):
    language_hint: Language | None = None  # None means "auto"


class ProposeRequest(Request):
    session_id: uuid.UUID
    order_line_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit: str | None = Field(default=None, max_length=20)
    vehicle_no: str | None = Field(default=None, max_length=30)
    dispatch_date: date | None = None
    note: str | None = Field(default=None, max_length=500)
    language: Language = "en"
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)


class DraftRequest(Request):
    draft_hash: str = Field(min_length=1, max_length=100)


class CommitRequest(Request):
    draft_id: uuid.UUID
    draft_hash: str = Field(min_length=1, max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=120)
