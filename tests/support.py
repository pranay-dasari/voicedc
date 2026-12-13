"""A seeded, really-committing test world, plus helpers to drive the services."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from fastapi import FastAPI
from sqlalchemy import func, select

from app.models import (
    AgentAction,
    Dispatch,
    DispatchDraft,
    DispatchLine,
    OrderLine,
    SalesOrder,
    User,
    VoiceSession,
)
from app.services.common import utcnow
from app.services.confirmation import Conversation, Utterance
from app.services.dispatch_service import DispatchService, Proposal

SEED_KEY = "seed-1007"


def spoken(draft: dict[str, Any], *replies: str) -> Conversation:
    """The agent finished the read-back a few seconds ago, then the clerk said `replies`."""
    ended = utcnow() - timedelta(seconds=10)
    conversation = Conversation()
    conversation.mark_read_back(
        uuid.UUID(draft["draft_id"]), draft["read_back"], ended - timedelta(seconds=4), ended
    )
    for index, reply in enumerate(replies):
        start = ended + timedelta(seconds=2 + index * 2)
        conversation.hear(Utterance(reply, start, start + timedelta(seconds=1)))
    return conversation


@dataclass
class World:
    app: FastAPI
    user_id: int

    @property
    def service(self) -> DispatchService:
        service: DispatchService = self.app.state.dispatch
        return service

    async def scalar(self, query: Any) -> Any:
        async with self.app.state.session_factory() as db:
            return await db.scalar(query)

    async def user(self, name: str) -> int:
        return int(await self.scalar(select(User.id).where(User.name == name)))

    async def new_session(self) -> uuid.UUID:
        session_id = uuid.uuid4()
        async with self.app.state.session_factory() as db, db.begin():
            db.add(VoiceSession(id=session_id, user_id=self.user_id, mode="mock"))
        return session_id

    async def line(self, order_no: str) -> OrderLine:
        query = select(OrderLine).join(SalesOrder).where(SalesOrder.order_no == order_no)
        async with self.app.state.session_factory() as db:
            line: OrderLine = (await db.scalars(query)).one()
            return line

    async def order_status(self, order_no: str) -> str:
        query = select(SalesOrder.status).where(SalesOrder.order_no == order_no)
        return str(await self.scalar(query))

    async def propose(
        self, session_id: uuid.UUID, order_no: str, quantity: int | str, **more: Any
    ) -> dict[str, Any]:
        line = await self.line(order_no)
        return await self.service.propose(
            self.user_id, Proposal(session_id, line.id, Decimal(quantity), **more)
        )

    async def commit(
        self, draft: dict[str, Any], conversation: Conversation | None = None, **more: Any
    ) -> dict[str, Any]:
        return await self.service.commit(
            self.user_id,
            uuid.UUID(draft["draft_id"]),
            draft["draft_hash"],
            conversation=conversation,
            **more,
        )

    async def tap(self, draft: dict[str, Any]) -> dict[str, Any]:
        return await self.service.confirm_tap(
            self.user_id, uuid.UUID(draft["draft_id"]), draft["draft_hash"]
        )

    async def cancel(self, draft: dict[str, Any]) -> dict[str, Any]:
        return await self.service.cancel(self.user_id, uuid.UUID(draft["draft_id"]))

    async def dispatch(self, order_no: str, quantity: int) -> dict[str, Any]:
        """A whole voice-confirmed dispatch in its own session."""
        draft = await self.propose(await self.new_session(), order_no, quantity)
        return await self.commit(draft, spoken(draft, "yes"))

    async def dispatches(self) -> list[Dispatch]:
        """Dispatches recorded by the test (the seed history row is excluded)."""
        query = select(Dispatch).where(Dispatch.idempotency_key != SEED_KEY).order_by(Dispatch.id)
        async with self.app.state.session_factory() as db:
            return list(await db.scalars(query))

    async def quantities(self) -> list[Decimal]:
        query = (
            select(DispatchLine.qty)
            .join(Dispatch)
            .where(Dispatch.idempotency_key != SEED_KEY)
            .order_by(DispatchLine.id)
        )
        async with self.app.state.session_factory() as db:
            return list(await db.scalars(query))

    async def draft(self, draft: dict[str, Any]) -> DispatchDraft:
        async with self.app.state.session_factory() as db:
            found: DispatchDraft | None = await db.get(DispatchDraft, uuid.UUID(draft["draft_id"]))
            assert found is not None
            return found

    async def draft_count(self) -> int:
        return int(await self.scalar(select(func.count()).select_from(DispatchDraft)))

    async def business_state(self) -> list[Any]:
        """Everything a refused or failed action must leave untouched."""
        async with self.app.state.session_factory() as db:
            lines = await db.execute(
                select(SalesOrder.order_no, SalesOrder.status, OrderLine.dispatched_qty)
                .join(OrderLine)
                .order_by(SalesOrder.order_no)
            )
            count = await db.scalar(select(func.count()).select_from(Dispatch))
            return [count, *(tuple(r) for r in lines)]

    async def actions(self, session_id: uuid.UUID) -> list[AgentAction]:
        query = (
            select(AgentAction)
            .where(AgentAction.session_id == session_id)
            .order_by(AgentAction.seq)
        )
        async with self.app.state.session_factory() as db:
            return list(await db.scalars(query))
