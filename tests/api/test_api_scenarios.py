"""The same scenarios through HTTP, where only a recorded tap can confirm."""

from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError
from support import World

from app.services.dispatch_service import DispatchService


async def new_session(client: AsyncClient) -> str:
    response = await client.post("/api/sessions", json={})
    assert response.json()["mode"] == "mock"
    return str(response.json()["session_id"])


async def search(client: AsyncClient, **params: str) -> dict[str, Any]:
    return dict((await client.get("/api/orders/search", params=params)).json())


async def propose(
    client: AsyncClient, session: str, order_no: str, quantity: int
) -> dict[str, Any]:
    line = (await search(client, order_ref=order_no))["choices"][0]["order_line_id"]
    body = {"session_id": session, "order_line_id": line, "quantity": quantity}
    return dict((await client.post("/api/dispatch/propose", json=body)).json())


async def tap(client: AsyncClient, draft: dict[str, Any]) -> dict[str, Any]:
    path = f"/api/dispatch/{draft['draft_id']}/confirm"
    return dict((await client.post(path, json={"draft_hash": draft["draft_hash"]})).json())


async def commit(client: AsyncClient, draft: dict[str, Any]) -> dict[str, Any]:
    body = {k: draft[k] for k in ("draft_id", "draft_hash", "idempotency_key")}
    return dict((await client.post("/api/dispatch/commit", json=body)).json())


async def record(client: AsyncClient, order_no: str, quantity: int) -> dict[str, Any]:
    draft = await propose(client, await new_session(client), order_no, quantity)
    await tap(client, draft)
    return await commit(client, draft)


async def test_sc01_full_dispatch_api(world: World, clerk_client: AsyncClient) -> None:
    await record(clerk_client, "1024", 20)
    saved = await record(clerk_client, "1024", 40)
    assert (saved["status"], saved["pending_qty"], saved["confirmed_via"]) == ("saved", 0, "tap")
    assert saved["is_mock"] is True
    assert await world.order_status("1024") == "closed"


async def test_sc02_and_sc03_partials_api(world: World, clerk_client: AsyncClient) -> None:
    first = await record(clerk_client, "1019", 30)
    assert first["pending_qty"] == 70
    assert await world.order_status("1019") == "part_dispatched"
    assert (await record(clerk_client, "1019", 20))["pending_qty"] == 50
    assert await world.quantities() == [Decimal(30), Decimal(20)]
    assert (await world.line("1019")).ordered_qty == Decimal(100)


async def test_sc04_unknown_order_api(world: World, clerk_client: AsyncClient) -> None:
    before = await world.business_state()
    assert (await search(clerk_client, order_ref="9999"))["status"] == "not_found"
    assert await world.business_state() == before
    assert await world.draft_count() == 0


async def test_sc05_ambiguous_api(world: World, clerk_client: AsyncClient) -> None:
    result = await search(clerk_client, customer="ABC Traders")
    assert result["status"] == "ambiguous"
    assert [c["order_no"] for c in result["choices"]] == ["1024", "1031"]
    assert await world.draft_count() == 0


async def test_sc06_misheard_api(world: World, clerk_client: AsyncClient) -> None:
    session = await new_session(clerk_client)
    wrong = await propose(clerk_client, session, "1024", 14)
    right = await propose(clerk_client, session, "1024", 40)
    assert (await tap(clerk_client, wrong))["status"] == "draft_cancelled"
    await tap(clerk_client, right)
    assert (await commit(clerk_client, right))["status"] == "saved"
    assert await world.quantities() == [Decimal(40)]


async def test_sc07_over_qty_api(world: World, clerk_client: AsyncClient) -> None:
    result = await propose(clerk_client, await new_session(clerk_client), "1011", 40)
    assert (result["status"], result["max_allowed"], result["pending_qty"]) == ("blocked", 20, 20)
    assert await world.draft_count() == 0


async def test_sc08_missing_field_api(world: World, clerk_client: AsyncClient) -> None:
    body = {"session_id": await new_session(clerk_client), "quantity": 40}
    response = await clerk_client.post("/api/dispatch/propose", json=body)
    assert response.status_code == 422
    assert "order_line_id" in response.json()["message"]
    assert await world.draft_count() == 0


async def test_sc09_idempotent_api(world: World, clerk_client: AsyncClient) -> None:
    draft = await propose(clerk_client, await new_session(clerk_client), "1011", 20)
    await tap(clerk_client, draft)
    saved, again = await commit(clerk_client, draft), await commit(clerk_client, draft)
    assert (saved["status"], again["status"]) == ("saved", "duplicate")
    assert again["dispatch_id"] == saved["dispatch_id"]
    assert len(await world.dispatches()) == 1


async def test_a_different_idempotency_key_is_refused(
    world: World, clerk_client: AsyncClient
) -> None:
    draft = await propose(clerk_client, await new_session(clerk_client), "1024", 5)
    await tap(clerk_client, draft)
    result = await commit(clerk_client, {**draft, "idempotency_key": "something-else"})
    assert result["status"] == "idempotency_key_mismatch"
    assert await world.dispatches() == []


async def test_sc10_cancel_api(world: World, clerk_client: AsyncClient) -> None:
    draft = await propose(clerk_client, await new_session(clerk_client), "1024", 40)
    cancelled = await clerk_client.post(f"/api/dispatch/{draft['draft_id']}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    assert (await commit(clerk_client, draft))["status"] == "draft_cancelled"
    assert await world.dispatches() == []


async def test_sc13_db_failure_api(
    world: World, clerk_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = await propose(clerk_client, await new_session(clerk_client), "1024", 40)
    await tap(clerk_client, draft)
    before = await world.business_state()

    async def fail(*_: Any) -> None:
        raise OperationalError("UPDATE", {}, Exception("secret-host-detail"))

    monkeypatch.setattr(DispatchService, "_apply_to_order", fail)
    body = {k: draft[k] for k in ("draft_id", "draft_hash")}
    response = await clerk_client.post("/api/dispatch/commit", json=body)
    assert response.status_code == 503
    assert response.json() == {
        "code": "save_failed",
        "message": "The save did not complete. It is safe to retry.",
    }
    assert await world.business_state() == before


async def test_sc18_false_confirm_api(world: World, clerk_client: AsyncClient) -> None:
    draft = await propose(clerk_client, await new_session(clerk_client), "1024", 40)
    before = await world.business_state()
    assert (await commit(clerk_client, draft))["status"] == "awaiting_confirmation"
    for claim in ({"confirmed": True}, {"transcript": "yes"}, {"confirmed_via": "voice"}):
        body = {"draft_id": draft["draft_id"], "draft_hash": draft["draft_hash"], **claim}
        assert (await clerk_client.post("/api/dispatch/commit", json=body)).status_code == 422
    assert await world.business_state() == before


async def test_session_actions_endpoint(world: World, clerk_client: AsyncClient) -> None:
    session = await new_session(clerk_client)
    await search(clerk_client, order_ref="1024", session_id=session)
    draft = await propose(clerk_client, session, "1024", 40)
    await tap(clerk_client, draft)
    await commit(clerk_client, draft)
    body = (await clerk_client.get(f"/api/sessions/{session}/actions")).json()
    assert [a["action"] for a in body["actions"]] == [
        "lookup_order",
        "validate",
        "propose_dispatch",
        "read_back",
        "confirm",
        "commit_dispatch",
    ]
    assert all(a["is_mock"] and a["at"].endswith("Z") for a in body["actions"])
    assert body["actions"][0]["latency_ms"] >= 0


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/orders/search?order_ref=1024"),
        ("post", "/api/sessions"),
        ("post", "/api/dispatch/propose"),
        ("post", "/api/dispatch/commit"),
    ],
)
async def test_api_requires_sign_in(client: AsyncClient, method: str, path: str) -> None:
    for headers in ({}, {"Authorization": "Bearer not-a-token"}):
        response = await client.request(method, path, headers=headers, json={})
        assert (response.status_code, response.json()["code"]) == (401, "unauthorized")


async def test_wrong_pin_and_unknown_user_look_the_same(world: World, client: AsyncClient) -> None:
    answers = [
        await client.post("/auth/demo-login", json={"name": name, "pin": "0000"})
        for name in ("clerk", "nobody")
    ]
    assert {a.status_code for a in answers} == {401}
    assert answers[0].json() == answers[1].json()


async def test_accounts_role_cannot_record(world: World, client: AsyncClient) -> None:
    login = await client.post("/auth/demo-login", json={"name": "accounts", "pin": "2222"})
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    response = await client.post("/api/sessions", json={}, headers=headers)
    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
