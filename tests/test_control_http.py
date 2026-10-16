import asyncio
import threading

import pytest
from aiohttp import web

from bot import api, db, gateways
from bridge_agent.control import HttpControl, Unauthorized
from core.controller import CallController, CallRequest
from pairing import pairing


@pytest.fixture
def server():
    loop = asyncio.new_event_loop()
    ready = threading.Event()
    box = {}

    async def start():
        conn = db.connect(":memory:")
        db.register_bridge(conn, "b1", owner_id=1, secret_hash=pairing.hash_secret("s"))
        db.approve_caller(conn, "b1", 42)
        box["conn"], box["ctl"] = conn, CallController(conn)
        runner = web.AppRunner(api.build(box["ctl"]))
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        box["runner"] = runner
        box["port"] = site._server.sockets[0].getsockname()[1]
        ready.set()

    def serve():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(start())
        loop.run_forever()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    ready.wait(5)

    def call(fn):
        return asyncio.run_coroutine_threadsafe(_sync(fn), loop).result(5)

    yield box["conn"], box["ctl"], f"http://127.0.0.1:{box['port']}", call
    asyncio.run_coroutine_threadsafe(box["runner"].cleanup(), loop).result(5)
    loop.call_soon_threadsafe(loop.stop)
    t.join(5)


async def _sync(fn):
    return fn()


def test_real_http_round_trip(server):
    conn, ctl, url, call = server
    control = HttpControl(url, "b1", "s")
    control.heartbeat("b1", "s", gateways.IDLE)
    handle = call(lambda: ctl.start_call(CallRequest("b1", 42, "+989121234567")))
    [cmd] = control.poll()
    assert cmd == {"type": "dial", "call_id": handle.call_id, "number": "+989121234567", "caller_id": 42}
    control.event(handle.call_id, "answered")
    assert call(lambda: db.get_bridge(conn, "b1")[3]) == gateways.IN_CALL
    control.event(handle.call_id, "ended", "busy")
    assert call(lambda: db.get_call(conn, handle.call_id)[5]) is not None


def test_wrong_secret_raises_unauthorized(server):
    _, _, url, _ = server
    with pytest.raises(Unauthorized):
        HttpControl(url, "b1", "wrong").poll()
