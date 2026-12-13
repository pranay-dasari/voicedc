from httpx import AsyncClient
from support import World


async def test_history_lists_own_dispatches_newest_first(
    world: World, clerk_client: AsyncClient
) -> None:
    await world.dispatch("1019", 30)
    await world.dispatch("1019", 20)
    rows = (await clerk_client.get("/api/dispatches")).json()["dispatches"]
    assert [(r["order_no"], r["qty"]) for r in rows[:2]] == [("1019", 20), ("1019", 30)]
    assert {r["billing_status"] for r in rows[:2]} == {"to_bill"}


async def test_history_is_scoped_by_role(world: World, client: AsyncClient) -> None:
    await world.dispatch("1019", 5)
    for name, pin, expected in (("accounts", "2222", 2), ("supervisor", "3333", 2)):
        login = await client.post("/auth/demo-login", json={"name": name, "pin": pin})
        headers = {"Authorization": f"Bearer {login.json()['token']}"}
        rows = (await client.get("/api/dispatches", headers=headers)).json()["dispatches"]
        assert len(rows) == expected  # the new dispatch and the seed history row
    other = World(world.app, await world.user("supervisor"))
    await other.dispatch("1019", 6)
    login = await client.post("/auth/demo-login", json={"name": "clerk", "pin": "1111"})
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    rows = (await client.get("/api/dispatches", headers=headers)).json()["dispatches"]
    assert 6 not in [r["qty"] for r in rows]


async def test_history_requires_sign_in(client: AsyncClient) -> None:
    assert (await client.get("/api/dispatches")).status_code == 401
