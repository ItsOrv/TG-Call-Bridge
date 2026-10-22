import asyncio

from aiohttp.test_utils import TestClient, TestServer

from bot import api, db, gateways
from core.controller import CallController, CallRequest
from pairing import pairing

AUTH = {"X-Bridge-Id": "b1", "Authorization": "Bearer s"}


def setup():
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash=pairing.hash_secret("s"))
    db.approve_caller(conn, "b1", 42)
    return conn, CallController(conn)


def run(controller, scenario, notify=None):
    async def go():
        async with TestClient(TestServer(api.build(controller, notify))) as client:
            return await scenario(client)
    return asyncio.run(go())


def test_heartbeat_marks_bridge_idle():
    conn, ctl = setup()

    async def scenario(client):
        resp = await client.post("/v1/heartbeat", json={"state": "idle"}, headers=AUTH)
        return resp.status

    assert run(ctl, scenario) == 200
    assert db.get_bridge(conn, "b1")[3] == gateways.IDLE


def test_wrong_secret_is_401():
    _, ctl = setup()

    async def scenario(client):
        bad = {"X-Bridge-Id": "b1", "Authorization": "Bearer nope"}
        a = await client.post("/v1/heartbeat", json={"state": "idle"}, headers=bad)
        b = await client.get("/v1/commands", headers=bad)
        c = await client.get("/v1/commands")
        return a.status, b.status, c.status

    assert run(ctl, scenario) == (401, 401, 401)


def test_bridge_cannot_report_quarantined():
    _, ctl = setup()

    async def scenario(client):
        resp = await client.post("/v1/heartbeat", json={"state": "quarantined"}, headers=AUTH)
        return resp.status

    assert run(ctl, scenario) == 400


def test_dial_reaches_the_bridge_and_events_come_back():
    conn, ctl = setup()
    db.record_heartbeat(conn, "b1", gateways.IDLE)
    handle = ctl.start_call(CallRequest("b1", 42, "+989121234567"))
    seen = []

    async def notify(h, event, result):
        seen.append((h.caller_id, event, result))

    async def scenario(client):
        cmds = await (await client.get("/v1/commands", headers=AUTH)).json()
        await client.post("/v1/events", json={"call_id": handle.call_id, "event": "answered"}, headers=AUTH)
        state_mid = db.get_bridge(conn, "b1")[3]
        await client.post("/v1/events", json={"call_id": handle.call_id, "event": "ended"}, headers=AUTH)
        return cmds, state_mid

    cmds, state_mid = run(ctl, scenario, notify)
    assert cmds["commands"][0]["type"] == "dial"
    assert state_mid == gateways.IN_CALL
    assert seen == [(42, "answered", "completed"), (42, "ended", "completed")]
    assert db.get_call(conn, handle.call_id)[5] is not None


def test_unknown_result_is_rejected():
    conn, ctl = setup()
    db.record_heartbeat(conn, "b1", gateways.IDLE)
    handle = ctl.start_call(CallRequest("b1", 42, "+989121234567"))

    async def scenario(client):
        resp = await client.post(
            "/v1/events",
            json={"call_id": handle.call_id, "event": "ended", "result": "whatever"},
            headers=AUTH,
        )
        return resp.status

    assert run(ctl, scenario) == 400
    assert db.get_call(conn, handle.call_id)[5] is None
