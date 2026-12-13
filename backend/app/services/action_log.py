"""The agent action log. Rows are written in their own transaction (D10), so refusals and
failures survive a rolled-back business transaction."""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import AgentAction, VoiceSession

logger = logging.getLogger("voicedc")


@dataclass
class Step:
    action: str
    actor: str = "backend"
    detail: dict[str, Any] = field(default_factory=dict)
    latency_ms: int | None = None


@dataclass
class Entry:
    """The timed step, plus rows to write just before and after it."""

    detail: dict[str, Any] = field(default_factory=dict)
    before: list[Step] = field(default_factory=list)
    after: list[Step] = field(default_factory=list)


def elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class ActionLog:
    def __init__(self, factory: async_sessionmaker[AsyncSession], is_mock: bool) -> None:
        self._factory = factory
        self.is_mock = is_mock

    async def record(self, session_id: uuid.UUID, *steps: Step) -> None:
        try:
            async with self._factory() as db, db.begin():
                # Serialises sequence numbers within one voice session.
                await db.execute(
                    select(VoiceSession.id)
                    .where(VoiceSession.id == session_id)
                    .with_for_update(key_share=True)
                )
                last = await db.scalar(
                    select(func.max(AgentAction.seq)).where(AgentAction.session_id == session_id)
                )
                db.add_all(
                    AgentAction(
                        session_id=session_id,
                        seq=(last or 0) + offset,
                        actor=step.actor,
                        action=step.action,
                        detail=step.detail,
                        latency_ms=step.latency_ms,
                        is_mock=self.is_mock,
                    )
                    for offset, step in enumerate(steps, start=1)
                )
        except Exception:
            # An audit failure must not turn a completed save into a reported failure.
            logger.exception("Could not write the action log for session %s", session_id)

    @asynccontextmanager
    async def timed(
        self, session_id: uuid.UUID | None, action: str, actor: str = "backend"
    ) -> AsyncIterator[Entry]:
        """Measure the block and log it. A raising block is logged as `error` and re-raised.

        Do not hold a database transaction open around this: enter it first.
        """
        entry = Entry()
        started = time.perf_counter()
        try:
            yield entry
        except Exception as exc:
            if session_id is not None:
                detail = {
                    **entry.detail,
                    "during": action,
                    "type": type(exc.__cause__ or exc).__name__,
                }
                await self.record(session_id, Step("error", "system", detail, elapsed_ms(started)))
            raise
        if session_id is not None:
            main = Step(action, actor, entry.detail, elapsed_ms(started))
            await self.record(session_id, *entry.before, main, *entry.after)
