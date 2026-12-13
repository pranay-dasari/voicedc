"""Fields heard so far in a session, so a clarification never loses them (scenario 8, A6).

Held in server memory only; nothing here is a draft or a business record.
"""

import uuid
from decimal import Decimal
from typing import Any

from app.services import phrases


class Intake:
    def __init__(self) -> None:
        self._known: dict[uuid.UUID, dict[str, Any]] = {}

    def update(self, session_id: uuid.UUID, language: str = "en", **heard: Any) -> dict[str, Any]:
        known = self._known.setdefault(session_id, {})
        known.update({k: v for k, v in heard.items() if v is not None})
        missing = [f for f in ("order_line_id", "quantity") if f not in known]
        if not missing:
            return {"status": "ready", "known": dict(known), "missing": [], "read_back": None}
        sentence = []
        if "quantity" in known:
            kept = phrases.number(Decimal(str(known["quantity"])))
            sentence.append(phrases.say(language, "kept_quantity", qty=kept))
        if "order_no" in known and "order_line_id" in known:
            sentence.append(phrases.say(language, "kept_order", order=known["order_no"]))
        ask = "ask_order" if missing[0] == "order_line_id" else "ask_quantity"
        sentence.append(phrases.say(language, ask))
        return {
            "status": "missing_fields",
            "known": dict(known),
            "missing": missing,
            "read_back": " ".join(sentence),
        }

    def clear(self, session_id: uuid.UUID) -> None:
        self._known.pop(session_id, None)
