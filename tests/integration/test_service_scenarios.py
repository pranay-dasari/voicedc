"""Scenarios of IMPLEMENTATION_PROMPT.md section 5 at service level, with no AI involved."""

import asyncio
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from support import World, spoken

from app.errors import ApiError
from app.models import DispatchDraft
from app.services import order_service, phrases
from app.services.common import utcnow
from app.services.confirmation import Utterance
from app.services.dispatch_service import DispatchService, draft_hash
from app.services.intake import Intake


async def look(world: World, **query: Any) -> dict[str, Any]:
    async with world.app.state.session_factory() as db:
        return await order_service.lookup(db, **query)


async def expire(world: World, draft: dict[str, Any]) -> None:
    async with world.app.state.session_factory() as db, db.begin():
        await db.execute(
            update(DispatchDraft)
            .where(DispatchDraft.id == uuid.UUID(draft["draft_id"]))
            .values(expires_at=utcnow() - timedelta(seconds=1))
        )


# -- the numbered scenarios ---------------------------------------------------


async def test_sc01_full_dispatch(world: World) -> None:
    await world.dispatch("1024", 20)  # precondition: 40 pending (D7)
    session = await world.new_session()
    found = await look(world, order_ref="1024", customer_name="ABC Traders")
    assert found["status"] == "found"
    assert found["choices"][0]["pending_qty"] == 40
    draft = await world.propose(session, "1024", 40)
    assert draft["pending_after"] == 0
    saved = await world.commit(draft, spoken(draft, "yes"))
    assert (saved["status"], saved["confirmed_via"], saved["pending_qty"]) == ("saved", "voice", 0)
    line = await world.line("1024")
    assert (line.dispatched_qty, line.pending_qty) == (Decimal(60), Decimal(0))
    assert await world.order_status("1024") == "closed"
    assert [d.session_id for d in await world.dispatches()].count(session) == 1


async def test_sc02_partial(world: World) -> None:
    before = (await world.line("1019")).ordered_qty
    saved = await world.dispatch("1019", 40)
    assert saved["status"] == "saved"
    line = await world.line("1019")
    assert str(line.ordered_qty) == str(before)
    assert (line.dispatched_qty, line.pending_qty) == (Decimal(40), Decimal(60))
    assert await world.order_status("1019") == "part_dispatched"


async def test_sc03_multi_partial(world: World) -> None:
    first = await world.dispatch("1019", 30)
    second = await world.dispatch("1019", 20)
    assert first["dispatch_id"] != second["dispatch_id"]
    assert await world.quantities() == [Decimal(30), Decimal(20)]
    assert (await world.line("1019")).pending_qty == Decimal(50)


async def test_partial_dispatch_preserves_order(world: World) -> None:
    await world.dispatch("1024", 40)
    line = await world.line("1024")
    assert (line.ordered_qty, line.pending_qty) == (Decimal(60), Decimal(20))


async def test_sc04_unknown_order(world: World) -> None:
    before = await world.business_state()
    result = await look(world, order_ref="9999")
    assert (result["status"], result["choices"]) == ("not_found", [])
    assert "repeat or spell" in result["read_back"]
    assert await world.business_state() == before
    assert await world.draft_count() == 0


async def test_sc05_ambiguous(world: World) -> None:
    before = await world.business_state()
    result = await look(world, customer_name="ABC Traders")
    assert result["status"] == "ambiguous"
    assert [(c["n"], c["order_no"], c["pending_qty"]) for c in result["choices"]] == [
        (1, "1024", 60),
        (2, "1031", 25),
    ]
    assert "1024" in result["read_back"] and "1031" in result["read_back"]
    assert await world.draft_count() == 0  # nothing exists that could be committed
    assert await world.business_state() == before
    draft = await world.propose(await world.new_session(), "1031", 5)  # the clerk picks 2
    assert (await world.commit(draft, spoken(draft, "yes")))["order_no"] == "1031"


async def test_sc06_misheard(world: World) -> None:
    session = await world.new_session()
    wrong = await world.propose(session, "1024", 14)
    assert "14 of 60" in wrong["read_back"]
    right = await world.propose(session, "1024", 40)
    assert (await world.commit(wrong, spoken(wrong, "yes")))["status"] == "draft_cancelled"
    assert (await world.commit(right, spoken(right, "yes")))["status"] == "saved"
    assert await world.quantities() == [Decimal(40)]


async def test_sc07_over_qty(world: World) -> None:
    before = await world.business_state()
    result = await world.propose(await world.new_session(), "1011", 40)
    assert result["status"] == "blocked"
    assert (result["reason"], result["max_allowed"]) == ("quantity_exceeds_pending", 20)
    assert result["read_back"] == ("Only 20 pieces are pending on order 1011. Shall I record 20?")
    assert await world.business_state() == before
    assert await world.draft_count() == 0


async def test_sc08_missing_field(world: World) -> None:
    session = await world.new_session()
    intake = Intake()
    before = await world.business_state()
    first = intake.update(session, quantity=40)
    assert (first["status"], first["missing"]) == ("missing_fields", ["order_line_id"])
    assert first["read_back"] == "40. Which order?"
    line = await world.line("1024")
    second = intake.update(session, order_line_id=line.id, order_no="1024")
    assert second["status"] == "ready"
    assert second["known"]["quantity"] == 40
    assert await world.business_state() == before


@pytest.mark.parametrize(("order_no", "quantity"), [("1024", 40), ("1011", 20)])
async def test_sc09_idempotent(world: World, order_no: str, quantity: int) -> None:
    """1011 uses up the whole pending quantity: the case D2 exists for."""
    draft = await world.propose(await world.new_session(), order_no, quantity)
    said = spoken(draft, "yes")
    saved = await world.commit(draft, said)
    again = await world.commit(draft, said)
    await expire(world, draft)
    much_later = await world.commit(draft)
    assert saved["status"] == "saved"
    for replay in (again, much_later):
        assert (replay["status"], replay["dispatch_id"]) == ("duplicate", saved["dispatch_id"])
    assert len(await world.dispatches()) == 1


async def test_sc10_cancel(world: World) -> None:
    before = await world.business_state()
    draft = await world.propose(await world.new_session(), "1024", 40)
    refused = await world.commit(draft, spoken(draft, "no, cancel"))
    assert refused["status"] == "awaiting_confirmation"
    assert (await world.cancel(draft))["status"] == "cancelled"
    assert (await world.draft(draft)).cancelled_at is not None
    assert (await world.tap(draft))["status"] == "draft_cancelled"
    assert (await world.commit(draft, spoken(draft, "yes")))["status"] == "draft_cancelled"
    assert await world.business_state() == before


async def test_sc13_db_failure(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    session = await world.new_session()
    draft = await world.propose(session, "1024", 40)
    before = await world.business_state()
    original = DispatchService._apply_to_order

    async def fail_after_writing(self: DispatchService, *args: Any) -> None:
        await original(self, *args)
        raise OperationalError("UPDATE", {}, Exception("connection lost"))

    monkeypatch.setattr(DispatchService, "_apply_to_order", fail_after_writing)
    with pytest.raises(ApiError) as failure:
        await world.commit(draft, spoken(draft, "yes"))
    assert failure.value.code == "save_failed"
    assert await world.business_state() == before
    assert (await world.draft(draft)).confirmed_at is None
    errors = [a for a in await world.actions(session) if a.action == "error"]
    assert errors[0].detail["type"] == "OperationalError"

    monkeypatch.setattr(DispatchService, "_apply_to_order", original)
    retried = await world.commit(draft, spoken(draft, "yes"))
    assert (retried["status"], retried["billing_status"]) == ("saved", "needs_review")
    assert len(await world.dispatches()) == 1


async def test_sc18_false_confirm(world: World) -> None:
    session = await world.new_session()
    draft = await world.propose(session, "1024", 40)
    before = await world.business_state()
    result = await world.commit(draft, spoken(draft), requested_by="model")
    assert result["status"] == "awaiting_confirmation"
    assert await world.business_state() == before
    refusal = (await world.actions(session))[-1]
    assert refusal.action == "commit_dispatch"
    assert refusal.detail["outcome"] == "awaiting_confirmation"
    assert refusal.detail["requested_by"] == "model"


# -- the gate and drafts -------------------------------------------------------


async def test_model_claiming_confirmation_without_transcript_is_rejected(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    result = await world.commit(draft, None, requested_by="model")
    assert result == {"status": "awaiting_confirmation", "reason": "no_read_back"}
    assert await world.dispatches() == []


async def test_commit_rejected_without_confirmation(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    assert (await world.commit(draft))["status"] == "awaiting_confirmation"
    assert (await world.commit(draft, spoken(draft, "save?")))["status"] == "awaiting_confirmation"
    assert await world.dispatches() == []


async def test_objection_after_a_tap_blocks_the_commit(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    assert (await world.tap(draft))["status"] == "confirmed"
    heard = spoken(draft)
    later = utcnow() + timedelta(seconds=1)
    heard.hear(Utterance("wait stop", later, later + timedelta(seconds=1)))
    assert (await world.commit(draft, heard))["status"] == "awaiting_confirmation"
    assert await world.dispatches() == []


async def test_read_back_string_matches_draft(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    assert draft["read_back"] == "Order 1024, ABC Traders. 40 of 60. 20 pending. Save?"
    stored = await world.draft(draft)
    assert stored.read_back == stored.payload["read_back"] == draft["read_back"]
    assert Decimal(stored.payload["quantity"]) == draft["dispatch_now"]


async def test_read_back_after_an_earlier_dispatch(world: World) -> None:
    await world.dispatch("1024", 20)
    draft = await world.propose(await world.new_session(), "1024", 30)
    assert draft["read_back"] == (
        "Order 1024, ABC Traders. 30 of 40 pending. 10 will remain. Save?"
    )


@pytest.mark.parametrize("language", phrases.LANGUAGES)
async def test_read_back_in_each_language_carries_backend_numbers(
    world: World, language: str
) -> None:
    draft = await world.propose(await world.new_session(), "1024", 38, language=language)
    for expected in ("1024", "ABC Traders", "38", "60", "22"):
        assert expected in draft["read_back"]


async def test_interruption_updates_draft(world: World) -> None:
    session = await world.new_session()
    old = await world.propose(session, "1024", 40)
    new = await world.propose(session, "1024", 38)
    assert new["pending_after"] == 22
    assert (await world.tap(old))["status"] == "draft_cancelled"
    assert (await world.commit(new, spoken(new, "yes")))["pending_qty"] == 22


async def test_blocked_proposal_also_retires_the_earlier_draft(world: World) -> None:
    session = await world.new_session()
    old = await world.propose(session, "1024", 40)
    assert (await world.propose(session, "1024", 80))["status"] == "blocked"
    assert (await world.commit(old, spoken(old, "yes")))["status"] == "draft_cancelled"


async def test_draft_hash_changes_on_edit(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    payload = (await world.draft(draft)).payload
    assert draft_hash(payload) == draft["draft_hash"]
    assert draft_hash({**payload, "quantity": "41.000"}) != draft["draft_hash"]
    tampered = {**draft, "draft_hash": "sha256:" + "0" * 64}
    assert (await world.commit(tampered, spoken(draft, "yes")))["status"] == "draft_changed"
    async with world.app.state.session_factory() as db, db.begin():
        await db.execute(update(DispatchDraft).values(payload={**payload, "quantity": "59.000"}))
    assert (await world.commit(draft, spoken(draft, "yes")))["status"] == "draft_changed"
    assert await world.dispatches() == []


async def test_draft_expiry(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    await expire(world, draft)
    assert (await world.tap(draft))["status"] == "draft_expired"
    assert (await world.commit(draft, spoken(draft, "yes")))["status"] == "draft_expired"
    assert await world.dispatches() == []


async def test_commit_revalidates_when_pending_has_moved(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    await world.dispatch("1024", 30)
    result = await world.commit(draft, spoken(draft, "yes"))
    assert (result["status"], result["max_allowed"]) == ("blocked", 30)
    assert (await world.draft(draft)).confirmed_at is None


async def test_concurrent_commits_one_wins(world: World) -> None:
    drafts = [await world.propose(await world.new_session(), "1024", 40) for _ in range(2)]
    results = await asyncio.gather(*(world.commit(d, spoken(d, "yes")) for d in drafts))
    assert sorted(r["status"] for r in results) == ["blocked", "saved"]
    assert (await world.line("1024")).pending_qty == Decimal(20)


async def test_concurrent_replays_of_one_draft_save_once(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 10)
    said = spoken(draft, "yes")
    results = await asyncio.gather(*(world.commit(draft, said) for _ in range(5)))
    assert sorted(r["status"] for r in results) == ["duplicate"] * 4 + ["saved"]
    assert len(await world.dispatches()) == 1


async def test_one_client_key_on_two_orders_saves_once(world: World) -> None:
    """Different order lines, so no shared row lock: the unique key has to decide."""
    key = "offline-shared-key"
    drafts = [
        await world.propose(await world.new_session(), order, 5, idempotency_key=key)
        for order in ("1019", "1024")
    ]
    results = await asyncio.gather(*(world.commit(d, spoken(d, "yes")) for d in drafts))
    assert sorted(r["status"] for r in results) == ["duplicate", "saved"]
    assert len(await world.dispatches()) == 1


async def test_similar_dispatch_is_flagged_not_blocked(world: World) -> None:
    await world.dispatch("1019", 10)
    draft = await world.propose(await world.new_session(), "1019", 10)
    assert draft["similar_recent"]
    assert draft["read_back"].startswith("A similar dispatch was recorded")
    saved = await world.commit(draft, spoken(draft, "yes"))
    assert (saved["status"], saved["billing_status"]) == ("saved", "needs_review")


async def test_replay_with_a_client_key_cannot_double_write(world: World) -> None:
    key = "offline-device-1-item-7"
    draft = await world.propose(await world.new_session(), "1019", 10, idempotency_key=key)
    saved = await world.commit(draft, spoken(draft, "yes"))
    replay = await world.propose(await world.new_session(), "1019", 10, idempotency_key=key)
    assert (replay["status"], replay["dispatch_id"]) == ("duplicate", saved["dispatch_id"])


async def test_another_users_draft_cannot_be_used(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 40)
    stranger = World(world.app, await world.user("supervisor"))
    assert (await stranger.tap(draft))["status"] == "draft_expired"
    assert (await stranger.commit(draft, spoken(draft, "yes")))["status"] == "draft_expired"


async def test_state_machine_transitions(world: World) -> None:
    """Look up -> validate -> read back -> confirm -> save once, in that order."""
    session = await world.new_session()
    draft = await world.propose(session, "1024", 40)
    assert (await world.commit(draft))["status"] == "awaiting_confirmation"
    await world.commit(draft, spoken(draft, "yes"))
    assert (await world.cancel(draft))["status"] == "already_committed"
    actions = await world.actions(session)
    assert [a.action for a in actions] == [
        "validate",
        "propose_dispatch",
        "read_back",
        "commit_dispatch",
        "confirm",
        "commit_dispatch",
        "confirm",
    ]
    assert [a.seq for a in actions] == list(range(1, 8))


async def test_action_log_has_latency(world: World) -> None:
    session = await world.new_session()
    draft = await world.propose(session, "1024", 40)
    await world.commit(draft, spoken(draft, "yes"))
    actions = await world.actions(session)
    assert all(a.is_mock for a in actions)  # GEMINI_MODE=mock
    for action in actions:
        # A read-back has no latency until audio is actually played.
        assert (action.latency_ms is None) == (action.action == "read_back")


# -- quantities and lookup -----------------------------------------------------


@pytest.mark.parametrize(
    ("quantity", "unit", "reason"),
    [
        ("0", None, "invalid_quantity"),
        ("-5", None, "invalid_quantity"),
        ("NaN", None, "invalid_quantity"),
        ("1.0001", None, "invalid_quantity"),
        ("2.5", None, "whole_number"),
        ("2", "boxes", "unit_mismatch"),
    ],
)
async def test_bad_quantities_are_blocked(
    world: World, quantity: str, unit: str | None, reason: str
) -> None:
    result = await world.propose(await world.new_session(), "1024", quantity, unit=unit)
    assert (result["status"], result["reason"]) == ("blocked", reason)
    assert await world.draft_count() == 0


async def test_unit_synonyms_are_accepted(world: World) -> None:
    draft = await world.propose(await world.new_session(), "1024", 5, unit="pcs")
    assert draft["status"] == "ok"


async def test_tool_lookup_by_alias_and_messy_number(world: World) -> None:
    assert len((await look(world, customer_name="abc"))["choices"]) == 2
    assert (await look(world, order_ref="order #10 24"))["status"] == "found"
    hinted = await look(world, customer_name="ABC Traders", item_hint="hex nut")
    assert (hinted["status"], hinted["choices"][0]["order_no"]) == ("found", "1031")


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ({"order_ref": "1042"}, "similar_order_number"),
        ({"order_ref": "1024", "customer_name": "Sample Co A"}, "customer_mismatch"),
        ({"order_ref": "9999", "customer_name": "Sample Co A"}, "order_number_not_found"),
        ({"customer_name": "Sample Co"}, "multiple_matches"),
        ({"customer_name": "ABC Trading", "item_hint": "bolt"}, "similar_customer"),
    ],
)
async def test_tool_lookup_never_auto_picks_an_approximate_match(
    world: World, query: dict[str, str], reason: str
) -> None:
    result = await look(world, **query)
    assert result["status"] == "ambiguous"
    assert result["choices"]
    if reason != "multiple_matches":
        assert result["reason"] == reason


async def test_tool_lookup_closed_order(world: World) -> None:
    for query in ({"order_ref": "1007"}, {"customer_name": "Shree Metals"}):
        result = await look(world, **query)
        assert (result["status"], result["read_back"]) == (
            "nothing_pending",
            "Nothing is pending on order 1007.",
        )
