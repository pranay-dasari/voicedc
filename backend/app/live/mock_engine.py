"""Deterministic mock conversation engine used when GEMINI_MODE=mock (spec §4, Phase 5).

Processes typed text messages as if Gemini had extracted them from speech.
Calls the same backend services that the live relay would call, so every
business rule is exercised identically.
"""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Any

from app.services import confirmation, phrases
from app.services.common import utcnow
from app.live.tools import ToolDispatcher

_NUMBER_WORDS = {
    "one": 1, "first": 1, "ek": 1,
    "two": 2, "second": 2, "do": 2,
    "three": 3, "third": 3, "teen": 3,
    "four": 4, "fourth": 4, "char": 4,
    "five": 5, "fifth": 5, "panch": 5,
}

_ORDER_RE = re.compile(r"\border\s*#?\s*(\d{3,6})\b", re.IGNORECASE)
_BARE_NUM_RE = re.compile(r"\b(\d{4,6})\b")
_QTY_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:pieces?|pcs?|nos?|kg|liters?|ltrs?|units?)?\b",
    re.IGNORECASE,
)
_CHOICE_RE = re.compile(r"\b(\d+)\b")


def _parse_order_ref(text: str) -> str | None:
    """Extract an order number from text, preferring the 'order N' pattern."""
    m = _ORDER_RE.search(text)
    if m:
        return m.group(1)
    # Bare 4–6 digit number
    m = _BARE_NUM_RE.search(text)
    return m.group(1) if m else None


def _parse_qty(text: str, reserved: str | None = None) -> str | None:
    """Extract a quantity, skipping the order-number candidate."""
    for m in _QTY_RE.finditer(text):
        candidate = m.group(1)
        if candidate != reserved:
            return candidate
    return None


def _parse_choice(text: str) -> int | None:
    lower = text.strip().lower()
    if lower in _NUMBER_WORDS:
        return _NUMBER_WORDS[lower]
    m = _CHOICE_RE.search(lower)
    return int(m.group(1)) if m else None


class MockEngine:
    """Processes one WebSocket text session in mock mode."""

    def __init__(self, dispatcher: ToolDispatcher, language: str = "en") -> None:
        self._d = dispatcher
        self._lang = language

        self._choices: list[dict[str, Any]] = []
        self._selected_line_id: int | None = None
        self._pending_qty: str | None = None
        self._pending_draft: dict[str, Any] | None = None

    # ------------------------------------------------------------------
    # Public handlers (called by relay)
    # ------------------------------------------------------------------

    async def handle_text(self, text: str) -> list[dict[str, Any]]:
        """Return a list of WS frames to send back to the client."""
        frames: list[dict[str, Any]] = [
            self._transcript("user", text),
            self._status("thinking"),
        ]

        # --- Draft pending: affirmative / negative / correction -----------
        if self._pending_draft:
            if confirmation.is_negative(text):
                frames += await self._do_cancel()
                frames.append(self._status("listening"))
                return frames
            if confirmation.is_affirmative(text):
                frames += await self._do_commit_voice(text)
                frames.append(self._status("idle" if not self._pending_draft else "listening"))
                return frames
            # Correction: if there is a new quantity in the text, re-propose it.
            order_ref = _parse_order_ref(text)
            reserved = order_ref
            qty = _parse_qty(text, reserved)
            if qty and self._selected_line_id:
                self._pending_qty = qty
                frames += await self._do_propose(self._selected_line_id, qty)
                frames.append(self._status("confirming" if self._pending_draft else "listening"))
                return frames
            # Not recognised
            ask = phrases.say(self._lang, "ask_quantity")
            frames.append(self._transcript("agent", ask))
            frames.append(self._status("listening"))
            return frames

        # --- Pending choice: select by number ---------------------------
        if self._choices:
            n = _parse_choice(text)
            if n is not None and 1 <= n <= len(self._choices):
                self._selected_line_id = self._choices[n - 1]["order_line_id"]
                self._choices = []
                if self._pending_qty:
                    frames += await self._do_propose(self._selected_line_id, self._pending_qty)
                else:
                    frames.append(self._transcript("agent", phrases.say(self._lang, "ask_quantity")))
                frames.append(self._status("confirming" if self._pending_draft else "listening"))
                return frames

        # --- Fresh utterance: parse order + qty -------------------------
        order_ref = _parse_order_ref(text)
        qty = _parse_qty(text, order_ref)
        if qty:
            self._pending_qty = qty

        if self._selected_line_id and qty:
            frames += await self._do_propose(self._selected_line_id, qty)
            frames.append(self._status("confirming" if self._pending_draft else "listening"))
            return frames

        if not order_ref and not self._selected_line_id:
            frames.append(self._transcript("agent", phrases.say(self._lang, "need_search")))
            frames.append(self._status("listening"))
            return frames

        frames += await self._do_lookup(order_ref, None)
        frames.append(self._status("confirming" if self._pending_draft else "listening"))
        return frames

    async def handle_tap_confirm(self, draft_id_str: str) -> list[dict[str, Any]]:
        try:
            draft_id = uuid.UUID(draft_id_str)
        except ValueError:
            return [{"type": "error", "code": "invalid_draft_id", "message": "Bad draft id."}]

        if not self._pending_draft or self._pending_draft["draft_id"] != draft_id_str:
            return [{"type": "error", "code": "draft_not_active", "message": "No active draft."}]

        confirmed = await self._d._dispatch_svc.confirm_tap(
            self._d._user_id, draft_id, self._pending_draft["draft_hash"]
        )
        frames: list[dict[str, Any]] = [
            self._action("confirm", detail={"outcome": confirmed["status"], "via": "tap"})
        ]
        if confirmed["status"] != "confirmed":
            frames.append({"type": "error", "code": confirmed["status"]})
            return frames

        result = await self._d._dispatch_svc.commit(
            self._d._user_id,
            draft_id,
            self._pending_draft["draft_hash"],
            conversation=self._d._conversation,
            requested_by="clerk",
        )
        frames.append(self._action("commit_dispatch", detail={"outcome": result["status"]}))
        if result["status"] in ("saved", "duplicate"):
            self._clear_state()
            frames.append({"type": "committed", **result})
        else:
            frames.append({"type": "error", "code": result["status"]})
        return frames

    async def handle_cancel(self) -> list[dict[str, Any]]:
        return await self._do_cancel()

    def handle_barge_in(self) -> list[dict[str, Any]]:
        return [self._action("barge_in"), self._status("listening")]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _do_lookup(
        self, order_ref: str | None, customer: str | None
    ) -> list[dict[str, Any]]:
        result = await self._d.run("lookup_order", {
            "order_ref": order_ref,
            "customer_name": customer,
        })
        frames: list[dict[str, Any]] = [
            self._action("lookup_order", detail={"outcome": result.get("status")})
        ]

        status = result.get("status")
        if status in ("not_found", "nothing_pending"):
            frames.append(self._transcript("agent", result["read_back"]))
        elif status == "found":
            line = result["choices"][0]
            self._selected_line_id = line["order_line_id"]
            if self._pending_qty:
                frames += await self._do_propose(self._selected_line_id, self._pending_qty)
            else:
                frames.append(self._transcript("agent", phrases.say(self._lang, "ask_quantity")))
        elif status == "ambiguous":
            self._choices = result["choices"]
            frames.append(self._transcript("agent", result["read_back"]))
            frames.append({"type": "choices", "orders": result["choices"]})
        else:
            frames.append(self._transcript("agent", result.get("read_back", "Something went wrong.")))
        return frames

    async def _do_propose(self, line_id: int, qty: str) -> list[dict[str, Any]]:
        result = await self._d.run("propose_dispatch", {
            "order_line_id": line_id,
            "quantity": qty,
        })
        frames: list[dict[str, Any]] = [
            self._action("propose_dispatch", detail={"outcome": result.get("status")})
        ]
        status = result.get("status")
        if status == "ok":
            self._pending_draft = result
            self._pending_qty = None
            frames.append(self._transcript("agent", result["read_back"]))
            frames.append({"type": "draft", "draft": result})
        elif status == "blocked":
            self._pending_draft = None
            frames.append(self._transcript("agent", result["read_back"]))
            frames.append({"type": "blocked", **result})
        else:
            frames.append(self._transcript("agent", result.get("read_back", "Could not validate.")))
        return frames

    async def _do_commit_voice(self, heard: str) -> list[dict[str, Any]]:
        if not self._pending_draft:
            return []
        # Record the utterance so the confirmation gate finds it.
        now = utcnow()
        self._d._conversation.hear(
            confirmation.Utterance(text=heard, started_at=now, ended_at=now, final=True)
        )
        draft_id = uuid.UUID(self._pending_draft["draft_id"])
        result = await self._d._dispatch_svc.commit(
            self._d._user_id,
            draft_id,
            self._pending_draft["draft_hash"],
            conversation=self._d._conversation,
            requested_by="clerk",
        )
        frames: list[dict[str, Any]] = [
            self._action("commit_dispatch", detail={"outcome": result["status"]})
        ]
        if result["status"] in ("saved", "duplicate"):
            self._clear_state()
            frames.append({"type": "committed", **result})
        elif result["status"] == "awaiting_confirmation":
            frames.append(self._transcript("agent", "Please say yes to confirm, or no to cancel."))
        elif result["status"] == "blocked":
            self._pending_draft = None
            frames.append(self._transcript("agent", result.get("read_back", "Blocked.")))
            frames.append({"type": "blocked", **result})
        else:
            frames.append({"type": "error", "code": result["status"]})
        return frames

    async def _do_cancel(self) -> list[dict[str, Any]]:
        frames: list[dict[str, Any]] = []
        if self._pending_draft:
            draft_id = uuid.UUID(self._pending_draft["draft_id"])
            await self._d._dispatch_svc.cancel(self._d._user_id, draft_id)
            frames.append(self._action("cancel", detail={"outcome": "cancelled"}))
        self._clear_state()
        frames.append(self._transcript("agent", "Cancelled. Nothing was saved."))
        frames.append({"type": "cancelled"})
        return frames

    def _clear_state(self) -> None:
        self._pending_draft = None
        self._selected_line_id = None
        self._choices = []
        self._pending_qty = None

    # ------------------------------------------------------------------
    # Frame builders
    # ------------------------------------------------------------------

    def _transcript(self, role: str, text: str, final: bool = True) -> dict[str, Any]:
        return {"type": "transcript", "role": role, "text": text, "final": final}

    def _status(self, state: str) -> dict[str, Any]:
        return {"type": "status", "state": state, "mock": True}

    def _action(self, action: str, latency_ms: int = 0, **kw: Any) -> dict[str, Any]:
        return {"type": "action", "action": action, "latency_ms": latency_ms, "detail": kw.get("detail", {}), "mock": True}
