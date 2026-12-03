"""Voice sessions, the agent action log, drafts and offline submissions."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, BigPk, CreatedAt


class VoiceSession(Base):
    __tablename__ = "voice_sessions"
    __table_args__ = (CheckConstraint("mode IN ('live','mock')", name="voice_sessions_mode_check"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    mode: Mapped[str]
    language_hint: Mapped[str] = mapped_column(server_default="auto")
    started_at: Mapped[CreatedAt]
    ended_at: Mapped[datetime | None]
    audio_in_tokens: Mapped[int] = mapped_column(server_default=text("0"))
    audio_out_tokens: Mapped[int] = mapped_column(server_default=text("0"))
    text_in_tokens: Mapped[int] = mapped_column(server_default=text("0"))
    text_out_tokens: Mapped[int] = mapped_column(server_default=text("0"))


class AgentAction(Base):
    __tablename__ = "agent_actions"
    __table_args__ = (
        CheckConstraint(
            "actor IN ('model','backend','clerk','system')", name="agent_actions_actor_check"
        ),
        UniqueConstraint("session_id", "seq", name="agent_actions_session_id_seq_key"),
    )

    id: Mapped[BigPk]
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("voice_sessions.id", ondelete="CASCADE")
    )
    seq: Mapped[int]
    actor: Mapped[str]
    action: Mapped[str]
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    latency_ms: Mapped[int | None]
    is_mock: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[CreatedAt]


class DispatchDraft(Base):
    """A proposal awaiting human confirmation. Not a business record."""

    __tablename__ = "dispatch_drafts"
    __table_args__ = (
        CheckConstraint(
            "confirmed_via IN ('voice','tap')", name="dispatch_drafts_confirmed_via_check"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("voice_sessions.id", ondelete="CASCADE")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    draft_hash: Mapped[str]
    read_back: Mapped[str]
    created_at: Mapped[CreatedAt]
    expires_at: Mapped[datetime]
    confirmed_at: Mapped[datetime | None]
    confirmed_via: Mapped[str | None]
    cancelled_at: Mapped[datetime | None]


class OfflineSubmission(Base):
    __tablename__ = "offline_submissions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','processing','awaiting_confirmation','committed',"
            "'failed','discarded')",
            name="offline_submissions_status_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    captured_at: Mapped[datetime]
    audio_ref: Mapped[str | None]
    typed_fallback: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="pending")
    created_at: Mapped[CreatedAt]
