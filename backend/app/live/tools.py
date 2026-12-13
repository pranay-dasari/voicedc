"""Tool declarations for the Gemini model and dispatcher that runs them (spec §4.3).

Function calling: Gemini requests a tool; this backend executes it and returns the result.
The model never writes to the database directly.
"""

from __future__ import annotations

import time
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services import order_service
from app.services.action_log import ActionLog, Step
from app.services.confirmation import Conversation
from app.services.dispatch_service import DispatchService, Proposal

# ---------------------------------------------------------------------------
# Declarations sent to the Live API (spec §4.3)
# ---------------------------------------------------------------------------

FUNCTION_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "lookup_order",
        "description": (
            "Find candidate sales orders by order number and/or customer name. "
            "Call this before assuming any order exists."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "order_ref": {
                    "type": "STRING",
                    "description": "Order number as heard, digits only if possible",
                },
                "customer_name": {"type": "STRING"},
                "item_hint": {"type": "STRING"},
            },
        },
    },
    {
        "name": "propose_dispatch",
        "description": (
            "Validate a dispatch and create a DRAFT. Does NOT save anything. "
            "Returns a read_back sentence to speak to the clerk VERBATIM."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "order_line_id": {"type": "INTEGER"},
                "quantity": {"type": "NUMBER"},
                "unit": {"type": "STRING"},
                "vehicle_no": {"type": "STRING"},
                "dispatch_date": {"type": "STRING", "description": "YYYY-MM-DD"},
                "note": {"type": "STRING"},
            },
            "required": ["order_line_id", "quantity"],
        },
    },
    {
        "name": "commit_dispatch",
        "description": (
            "Commit a previously proposed draft. "
            "Fails unless the clerk has already confirmed THIS draft."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "draft_id": {"type": "STRING"},
                "draft_hash": {"type": "STRING"},
            },
            "required": ["draft_id", "draft_hash"],
        },
    },
]


# ---------------------------------------------------------------------------
# Dispatcher (called by both mock engine and live relay)
# ---------------------------------------------------------------------------


class ToolDispatcher:
    """Executes tool calls on behalf of the model.  The model has no DB handle."""

    def __init__(
        self,
        session_id: uuid.UUID,
        user_id: int,
        factory: Any,
        dispatch_svc: DispatchService,
        action_log: ActionLog,
        conversation: Conversation,
        language: str = "en",
    ) -> None:
        self._session_id = session_id
        self._user_id = user_id
        self._factory = factory
        self._dispatch_svc = dispatch_svc
        self._action_log = action_log
        self._conversation = conversation
        self._language = language

        # Mutable relay state (updated by propose_dispatch results)
        self.last_draft: dict[str, Any] | None = None

    async def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch a tool call and return the result dict."""
        started = time.perf_counter()
        try:
            if name == "lookup_order":
                result = await self._lookup_order(args)
            elif name == "propose_dispatch":
                result = await self._propose_dispatch(args)
            elif name == "commit_dispatch":
                result = await self._commit_dispatch(args)
            else:
                result = {"error": f"unknown tool: {name}"}
            latency = round((time.perf_counter() - started) * 1000)
            await self._action_log.record(
                self._session_id,
                Step(name, "model", {"outcome": result.get("status", "ok")}, latency),
            )
            return result
        except Exception as exc:
            latency = round((time.perf_counter() - started) * 1000)
            await self._action_log.record(
                self._session_id,
                Step(name, "model", {"error": str(exc)}, latency),
            )
            return {"error": str(exc)}

    async def _lookup_order(self, args: dict[str, Any]) -> dict[str, Any]:
        async with self._factory() as db:
            return await order_service.lookup(
                db,
                order_ref=args.get("order_ref"),
                customer_name=args.get("customer_name"),
                item_hint=args.get("item_hint"),
                language=self._language,
            )

    async def _propose_dispatch(self, args: dict[str, Any]) -> dict[str, Any]:
        try:
            qty = Decimal(str(args["quantity"])).quantize(Decimal("0.001"))
        except (InvalidOperation, KeyError):
            return {"status": "blocked", "reason": "invalid_quantity", "read_back": "Invalid quantity."}

        dispatch_date_raw = args.get("dispatch_date")
        dispatch_date = None
        if dispatch_date_raw:
            try:
                dispatch_date = date.fromisoformat(dispatch_date_raw)
            except ValueError:
                pass

        proposal = Proposal(
            session_id=self._session_id,
            order_line_id=int(args["order_line_id"]),
            quantity=qty,
            unit=args.get("unit"),
            vehicle_no=args.get("vehicle_no"),
            dispatch_date=dispatch_date,
            note=args.get("note"),
            language=self._language,
            source="voice",
        )
        result = await self._dispatch_svc.propose(self._user_id, proposal)

        if result.get("status") == "ok":
            self.last_draft = result
            # Record read-back in conversation so the confirmation gate can find it.
            from datetime import timedelta

            from app.services.common import utcnow

            now = utcnow()
            read_len = len(result["read_back"])
            duration = timedelta(seconds=max(2.0, read_len * 0.06))
            self._conversation.mark_read_back(
                uuid.UUID(result["draft_id"]),
                result["read_back"],
                started_at=now,
                ended_at=now + duration,
            )

        return result

    async def _commit_tap(self, draft_id: uuid.UUID) -> list[dict[str, Any]]:
        """Handle a UI tap-confirm in live mode."""
        if self.last_draft is None or uuid.UUID(self.last_draft["draft_id"]) != draft_id:
            return [{"type": "error", "code": "stale_draft", "message": "Draft not found."}]
        result = await self._dispatch_svc.commit(
            self._user_id,
            draft_id,
            self.last_draft.get("draft_hash", ""),
            conversation=None,  # tap bypasses voice confirmation gate
            requested_by="clerk",
        )
        if result.get("status") in ("saved", "duplicate"):
            self.last_draft = None
            return [{"type": "committed", **result}]
        elif result.get("status") == "blocked":
            return [{"type": "blocked", **result}]
        return [{"type": "error", "code": "commit_failed", "message": result.get("read_back", "Could not save.")}]

    async def _cancel(self, draft_id_str: str) -> list[dict[str, Any]]:
        """Handle a cancel frame in live mode."""
        if self.last_draft is None:
            return [{"type": "cancelled"}]
        try:
            draft_id = uuid.UUID(draft_id_str) if draft_id_str else uuid.UUID(self.last_draft["draft_id"])
        except ValueError:
            draft_id = uuid.UUID(self.last_draft["draft_id"])
        await self._dispatch_svc.cancel(self._user_id, draft_id)
        self.last_draft = None
        return [{"type": "cancelled"}]

    async def _commit_dispatch(self, args: dict[str, Any]) -> dict[str, Any]:
        try:
            draft_id = uuid.UUID(args["draft_id"])
        except (KeyError, ValueError):
            return {"status": "draft_expired"}

        return await self._dispatch_svc.commit(
            self._user_id,
            draft_id,
            args.get("draft_hash", ""),
            conversation=self._conversation,
            requested_by="model",
        )
