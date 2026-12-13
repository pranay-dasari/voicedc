"""Propose, confirm, cancel and commit a dispatch (IMPLEMENTATION_PROMPT.md 4.3).

Function calling: Gemini requests a tool; this backend executes it and returns the result.
The model never writes to the database directly. Every method returns a plain JSON-safe dict.
"""

import hashlib
import json
import time
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.errors import ApiError
from app.models import (
    AgentAction,
    Customer,
    Dispatch,
    DispatchDraft,
    DispatchLine,
    Item,
    OrderLine,
    SalesOrder,
    VoiceSession,
)
from app.services import confirmation, phrases
from app.services.action_log import ActionLog, Step, elapsed_ms
from app.services.common import as_number, business_today, iso, utcnow

SIMILAR_WINDOW = timedelta(minutes=10)
THOUSANDTH = Decimal("0.001")
MAX_QUANTITY = Decimal("999999999.999")
_PIECE_WORDS = {"piece", "pieces", "pc", "pcs", "nos"}


@dataclass(frozen=True)
class Proposal:
    session_id: uuid.UUID
    order_line_id: int
    quantity: Decimal
    unit: str | None = None
    vehicle_no: str | None = None
    dispatch_date: date | None = None
    note: str | None = None
    language: str = "en"
    idempotency_key: str | None = None  # supplied only for offline replay (D6)
    source: Literal["voice", "manual", "offline_sync"] = "manual"


def draft_hash(payload: dict[str, Any]) -> str:
    """One canonical serialisation: sorted keys, no whitespace."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"sha256:{hashlib.sha256(canonical.encode()).hexdigest()}"


def normalise_unit(unit: str | None, line_unit: str) -> str:
    if not unit or not unit.strip():
        return line_unit
    word = unit.strip().casefold()
    return "pieces" if word in _PIECE_WORDS else word


async def owned_session(
    db: AsyncSession, session_id: uuid.UUID, user_id: int, *, lock: bool = False
) -> VoiceSession:
    query = select(VoiceSession).where(
        VoiceSession.id == session_id, VoiceSession.user_id == user_id
    )
    if lock:
        query = query.with_for_update(key_share=True)
    found = (await db.scalars(query)).one_or_none()
    if found is None:
        raise ApiError(404, "session_not_found", "Session not found.")
    return found


async def _dispatch_by_key(db: AsyncSession, key: str) -> Dispatch | None:
    return (await db.scalars(select(Dispatch).where(Dispatch.idempotency_key == key))).one_or_none()


async def _has_similar(db: AsyncSession, order_line_id: int, quantity: Decimal) -> bool:
    query = (
        select(Dispatch.id)
        .join(DispatchLine, DispatchLine.dispatch_id == Dispatch.id)
        .where(
            DispatchLine.order_line_id == order_line_id,
            DispatchLine.qty == quantity,
            Dispatch.created_at > func.now() - SIMILAR_WINDOW,
        )
        .limit(1)
    )
    return await db.scalar(query) is not None


async def _supersede_open_drafts(db: AsyncSession, session_id: uuid.UUID) -> None:
    """D3: a new proposal makes every earlier uncommitted draft of the session unusable."""
    committed = exists().where(
        Dispatch.idempotency_key == DispatchDraft.payload["idempotency_key"].astext
    )
    await db.execute(
        update(DispatchDraft)
        .where(
            DispatchDraft.session_id == session_id,
            DispatchDraft.cancelled_at.is_(None),
            ~committed,
        )
        .values(cancelled_at=utcnow())
    )


async def _existing_result(db: AsyncSession, dispatch: Dispatch, language: str) -> dict[str, Any]:
    row = (
        await db.execute(
            select(SalesOrder.order_no, DispatchLine.qty, OrderLine.pending_qty)
            .select_from(DispatchLine)
            .join(OrderLine, OrderLine.id == DispatchLine.order_line_id)
            .join(SalesOrder, SalesOrder.id == OrderLine.order_id)
            .where(DispatchLine.dispatch_id == dispatch.id)
        )
    ).one()
    return {
        "status": "duplicate",
        "dispatch_id": dispatch.id,
        "order_no": row.order_no,
        "dispatched_qty": as_number(row.qty),
        "pending_qty": as_number(row.pending_qty),
        "billing_status": dispatch.billing_status,
        "language": language,
        "is_mock": dispatch.is_mock,
    }


def _blocked(
    language: str, reason: str, order_no: str, pending: Decimal, unit: str
) -> dict[str, Any]:
    key = {"quantity_exceeds_pending": "over", "invalid_quantity": "ask_quantity"}.get(
        reason, reason
    )
    return {
        "status": "blocked",
        "reason": reason,
        "order_no": order_no,
        "max_allowed": as_number(pending),
        "pending_qty": as_number(pending),
        "read_back": phrases.say(
            language,
            key,
            order=order_no,
            pending=phrases.number(pending),
            unit=phrases.unit_name(language, unit),
        ),
    }


def _refusal(
    language: str, line: OrderLine, order: SalesOrder, quantity: Decimal, unit: str
) -> dict[str, Any] | None:
    """Every rule a quantity must pass, checked at proposal and again at commit."""
    pending = line.pending_qty
    reason = None
    if order.status == "cancelled":
        reason, pending = "order_cancelled", Decimal(0)
    elif pending <= 0:
        reason = "nothing_pending"
    elif unit != line.unit:
        reason = "unit_mismatch"
    elif not quantity.is_finite() or not 0 < quantity <= MAX_QUANTITY:
        reason = "invalid_quantity"
    elif quantity != quantity.quantize(THOUSANDTH):
        reason = "invalid_quantity"
    elif line.unit == "pieces" and quantity != quantity.to_integral_value():
        reason = "whole_number"
    elif quantity > pending:
        reason = "quantity_exceeds_pending"
    return (
        None if reason is None else _blocked(language, reason, order.order_no, pending, line.unit)
    )


class DispatchService:
    def __init__(
        self, factory: async_sessionmaker[AsyncSession], settings: Settings, log: ActionLog
    ) -> None:
        self._factory = factory
        self._settings = settings
        self._log = log

    # -- propose --------------------------------------------------------------

    async def propose(self, user_id: int, proposal: Proposal) -> dict[str, Any]:
        """Validate and create a DRAFT. Nothing is dispatched here."""
        if proposal.language not in phrases.LANGUAGES:
            raise ApiError(422, "unsupported_language", "Unsupported language.")
        async with self._factory() as db:
            await owned_session(db, proposal.session_id, user_id)

        async with self._log.timed(proposal.session_id, "propose_dispatch") as entry:
            async with self._factory() as db, db.begin():
                await owned_session(db, proposal.session_id, user_id, lock=True)
                await _supersede_open_drafts(db, proposal.session_id)
                result = await self._build_draft(db, proposal)
            entry.detail.update(
                order_line_id=proposal.order_line_id,
                quantity=str(proposal.quantity),
                outcome=result["status"],
            )
            validation = result.pop("_validation", None)
            if validation:
                entry.before.append(validation)
            if result["status"] == "ok":
                entry.detail["draft_id"] = result["draft_id"]
                # Spoken latency is only known once audio plays, so it stays empty here.
                entry.after.append(Step("read_back", detail={"text": result["read_back"]}))
        return result

    async def _build_draft(self, db: AsyncSession, proposal: Proposal) -> dict[str, Any]:
        started = time.perf_counter()
        row = (
            await db.execute(
                select(OrderLine, SalesOrder, Customer, Item)
                .join(SalesOrder, SalesOrder.id == OrderLine.order_id)
                .join(Customer, Customer.id == SalesOrder.customer_id)
                .join(Item, Item.id == OrderLine.item_id)
                .where(OrderLine.id == proposal.order_line_id)
            )
        ).one_or_none()
        language = proposal.language
        if row is None:
            return {
                "status": "not_found",
                "reason": "order_line_not_found",
                "read_back": phrases.say(language, "not_found"),
            }
        line, order, customer, item = row

        if proposal.idempotency_key:
            existing = await _dispatch_by_key(db, proposal.idempotency_key)
            if existing:
                return await _existing_result(db, existing, language)

        unit = normalise_unit(proposal.unit, line.unit)
        refusal = _refusal(language, line, order, proposal.quantity, unit)
        similar = refusal is None and await _has_similar(db, line.id, proposal.quantity)
        validation = Step(
            "validate",
            detail={
                "quantity": str(proposal.quantity),
                "pending": str(line.pending_qty),
                "outcome": refusal["reason"] if refusal else "ok",
                "similar_recent": similar,
            },
            latency_ms=elapsed_ms(started),
        )
        if refusal:
            return {**refusal, "_validation": validation}

        draft_id = uuid.uuid4()
        pending_after = line.pending_qty - proposal.quantity
        sentence = phrases.read_back(
            language,
            order=order.order_no,
            customer=customer.name,
            qty=proposal.quantity,
            ordered=line.ordered_qty,
            pending=line.pending_qty,
            similar=similar,
        )
        dispatch_date = proposal.dispatch_date or business_today()
        key = proposal.idempotency_key or f"{proposal.session_id}-{draft_id}-v1"
        payload: dict[str, Any] = {
            "draft_id": str(draft_id),
            "session_id": str(proposal.session_id),
            "order_line_id": line.id,
            "quantity": str(proposal.quantity.quantize(THOUSANDTH)),
            "unit": unit,
            "vehicle_no": proposal.vehicle_no,
            "dispatch_date": dispatch_date.isoformat(),
            "note": proposal.note,
            "language": language,
            "read_back": sentence,
            "idempotency_key": key,
            "source": proposal.source,
        }
        expires_at = utcnow() + timedelta(seconds=self._settings.draft_ttl_seconds)
        digest = draft_hash(payload)
        db.add(
            DispatchDraft(
                id=draft_id,
                session_id=proposal.session_id,
                payload=payload,
                draft_hash=digest,
                read_back=sentence,
                expires_at=expires_at,
            )
        )
        return {
            "status": "ok",
            "draft_id": str(draft_id),
            "draft_hash": digest,
            "idempotency_key": key,
            "order_no": order.order_no,
            "customer": customer.name,
            "item": item.name,
            "order_line_id": line.id,
            "unit": unit,
            "ordered_qty": as_number(line.ordered_qty),
            "already_dispatched": as_number(line.dispatched_qty),
            "pending_qty": as_number(line.pending_qty),
            "dispatch_now": as_number(proposal.quantity),
            "pending_after": as_number(pending_after),
            "vehicle_no": proposal.vehicle_no,
            "dispatch_date": dispatch_date.isoformat(),
            "note": proposal.note,
            "language": language,
            "read_back": sentence,
            "similar_recent": similar,
            "expires_at": iso(expires_at),
            "is_mock": self._log.is_mock,
            "_validation": validation,
        }

    # -- tap confirm and cancel ------------------------------------------------

    async def _session_of(self, draft_id: uuid.UUID, user_id: int) -> uuid.UUID | None:
        """The draft's session, only if the draft belongs to this user."""
        async with self._factory() as db:
            return await db.scalar(
                select(DispatchDraft.session_id)
                .join(VoiceSession, VoiceSession.id == DispatchDraft.session_id)
                .where(DispatchDraft.id == draft_id, VoiceSession.user_id == user_id)
            )

    async def _locked_draft(self, db: AsyncSession, draft_id: uuid.UUID) -> DispatchDraft:
        query = select(DispatchDraft).where(DispatchDraft.id == draft_id).with_for_update()
        return (await db.scalars(query)).one()

    @staticmethod
    def _unusable(draft: DispatchDraft, claimed_hash: str) -> str | None:
        if draft.cancelled_at is not None:
            return "draft_cancelled"
        if draft.expires_at <= utcnow():
            return "draft_expired"
        if claimed_hash != draft.draft_hash or claimed_hash != draft_hash(draft.payload):
            return "draft_changed"
        return None

    async def confirm_tap(
        self, user_id: int, draft_id: uuid.UUID, claimed_hash: str
    ) -> dict[str, Any]:
        """Record that the clerk tapped confirm on exactly this draft."""
        session_id = await self._session_of(draft_id, user_id)
        if session_id is None:
            return {"status": "draft_expired"}
        async with self._log.timed(session_id, "confirm", actor="clerk") as entry:
            async with self._factory() as db, db.begin():
                draft = await self._locked_draft(db, draft_id)
                existing = await _dispatch_by_key(db, draft.payload["idempotency_key"])
                if existing:
                    result = await _existing_result(db, existing, draft.payload["language"])
                elif problem := self._unusable(draft, claimed_hash):
                    result = {"status": problem}
                else:
                    draft.confirmed_at, draft.confirmed_via = utcnow(), "tap"
                    result = {
                        "status": "confirmed",
                        "draft_id": str(draft_id),
                        "confirmed_via": "tap",
                    }
            entry.detail.update(draft_id=str(draft_id), via="tap", outcome=result["status"])
        return result

    async def cancel(self, user_id: int, draft_id: uuid.UUID) -> dict[str, Any]:
        session_id = await self._session_of(draft_id, user_id)
        if session_id is None:
            return {"status": "draft_expired"}
        async with self._log.timed(session_id, "confirm", actor="clerk") as entry:
            async with self._factory() as db, db.begin():
                draft = await self._locked_draft(db, draft_id)
                existing = await _dispatch_by_key(db, draft.payload["idempotency_key"])
                if existing:
                    result: dict[str, Any] = {
                        "status": "already_committed",
                        "dispatch_id": existing.id,
                    }
                else:
                    draft.cancelled_at = draft.cancelled_at or utcnow()
                    result = {"status": "cancelled", "draft_id": str(draft_id)}
            entry.detail.update(draft_id=str(draft_id), outcome=result["status"])
        return result

    # -- commit ----------------------------------------------------------------

    async def commit(
        self,
        user_id: int,
        draft_id: uuid.UUID,
        claimed_hash: str,
        *,
        idempotency_key: str | None = None,
        conversation: confirmation.Conversation | None = None,
        requested_by: Literal["clerk", "model"] = "clerk",
    ) -> dict[str, Any]:
        """The confirmation gate. `conversation` is the server's own transcript; a caller
        saying that the clerk agreed counts for nothing."""
        session_id = await self._session_of(draft_id, user_id)
        if session_id is None:
            return {"status": "draft_expired"}
        async with self._log.timed(session_id, "commit_dispatch") as entry:
            entry.detail.update(draft_id=str(draft_id), requested_by=requested_by)
            try:
                try:
                    result = await self._commit_once(
                        user_id,
                        draft_id,
                        claimed_hash,
                        idempotency_key,
                        conversation or confirmation.Conversation(),
                    )
                except IntegrityError as exc:
                    if "dispatches_idempotency_key_key" not in str(exc):
                        raise
                    # Lost a race on the same key: report the record that won.
                    result = await self._winner(draft_id)
            except Exception as exc:
                raise ApiError(
                    503, "save_failed", "The save did not complete. It is safe to retry."
                ) from exc
            voice = result.pop("_voice", None)
            if voice:
                entry.before.append(voice)
            entry.detail["outcome"] = result["status"]
            for key in ("reason", "dispatch_id"):
                if key in result:
                    entry.detail[key] = result[key]
        return result

    async def _winner(self, draft_id: uuid.UUID) -> dict[str, Any]:
        async with self._factory() as db:
            draft = (
                await db.scalars(select(DispatchDraft).where(DispatchDraft.id == draft_id))
            ).one()
            existing = await _dispatch_by_key(db, draft.payload["idempotency_key"])
            if existing is None:
                raise RuntimeError("idempotency conflict without a stored dispatch")
            return await _existing_result(db, existing, draft.payload["language"])

    async def _commit_once(
        self,
        user_id: int,
        draft_id: uuid.UUID,
        claimed_hash: str,
        idempotency_key: str | None,
        conversation: confirmation.Conversation,
    ) -> dict[str, Any]:
        """One transaction. Lock order: draft, sales order, order line."""
        async with self._factory() as db, db.begin():
            draft = await self._locked_draft(db, draft_id)
            payload = draft.payload
            language, key = payload["language"], payload["idempotency_key"]
            if idempotency_key is not None and idempotency_key != key:
                return {"status": "idempotency_key_mismatch"}

            order_id = (
                await db.scalars(
                    select(OrderLine.order_id).where(OrderLine.id == payload["order_line_id"])
                )
            ).one()
            order = (
                await db.scalars(
                    select(SalesOrder).where(SalesOrder.id == order_id).with_for_update()
                )
            ).one()
            line = (
                await db.scalars(
                    select(OrderLine)
                    .where(OrderLine.id == payload["order_line_id"])
                    .with_for_update()
                )
            ).one()

            # D2: a replay of a saved dispatch is reported as such before any other check.
            existing = await _dispatch_by_key(db, key)
            if existing:
                return await _existing_result(db, existing, language)
            if problem := self._unusable(draft, claimed_hash):
                return {"status": problem}

            started = time.perf_counter()
            if draft.confirmed_at is not None:
                if confirmation.negative_since(conversation, draft_id, draft.confirmed_at):
                    return {"status": "awaiting_confirmation", "reason": "negative"}
                via, heard = draft.confirmed_via, None
            else:
                verdict = confirmation.evaluate(
                    conversation, draft_id, self._settings.confirm_window_seconds
                )
                if not verdict.confirmed:
                    return {"status": "awaiting_confirmation", "reason": verdict.reason.value}
                via, heard = "voice", verdict.heard
            gate_ms = elapsed_ms(started)

            quantity = Decimal(payload["quantity"])
            if refusal := _refusal(language, line, order, quantity, payload["unit"]):
                return refusal

            needs_review = (
                payload["source"] == "offline_sync"
                or await _has_similar(db, line.id, quantity)
                or await db.scalar(
                    select(AgentAction.id)
                    .where(
                        AgentAction.session_id == draft.session_id, AgentAction.action == "error"
                    )
                    .limit(1)
                )
                is not None
            )
            if draft.confirmed_at is None:
                draft.confirmed_at, draft.confirmed_via = utcnow(), "voice"
            dispatch = Dispatch(
                order_id=order.id,  # taken from the locked line, so header and line agree
                dispatch_date=date.fromisoformat(payload["dispatch_date"]),
                vehicle_no=payload["vehicle_no"],
                note=payload["note"],
                recorded_by=user_id,
                session_id=draft.session_id,
                source=payload["source"],
                idempotency_key=key,
                billing_status="needs_review" if needs_review else "to_bill",
                is_mock=self._log.is_mock,
                lines=[DispatchLine(order_line_id=line.id, qty=quantity, unit=payload["unit"])],
            )
            db.add(dispatch)
            await db.flush()
            await self._apply_to_order(db, order, line, quantity)
            await db.refresh(line)  # pending_qty is read from the generated column

            result: dict[str, Any] = {
                "status": "saved",
                "dispatch_id": dispatch.id,
                "order_no": order.order_no,
                "dispatched_qty": as_number(quantity),
                "pending_qty": as_number(line.pending_qty),
                "billing_status": dispatch.billing_status,
                "confirmed_via": via,
                "committed_at": iso(utcnow()),
                "language": language,
                "is_mock": self._log.is_mock,
            }
            if heard is not None:
                result["_voice"] = Step(
                    "confirm", "clerk", {"via": "voice", "heard": heard}, gate_ms
                )
        return result

    async def _apply_to_order(
        self, db: AsyncSession, order: SalesOrder, line: OrderLine, quantity: Decimal
    ) -> None:
        await db.execute(
            update(OrderLine)
            .where(OrderLine.id == line.id)
            .values(dispatched_qty=OrderLine.dispatched_qty + quantity)
        )
        still_open = await db.scalar(
            select(func.count())
            .select_from(OrderLine)
            .where(OrderLine.order_id == order.id, OrderLine.pending_qty > 0)
        )
        order.status = "part_dispatched" if still_open else "closed"
        await db.flush()
