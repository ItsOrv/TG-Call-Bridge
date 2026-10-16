import logging

from aiohttp import web

from bot import gateways
from core.controller import AuthDenied

log = logging.getLogger("call-bridge.api")

REPORTABLE_STATES = {gateways.IDLE, gateways.DIALING, gateways.IN_CALL, gateways.FAILED}
RESULTS = {"completed", "failed", "no_answer", "busy", "declined", "timeout"}


def _creds(request: web.Request) -> tuple[str, str]:
    bridge_id = request.headers.get("X-Bridge-Id", "")
    auth = request.headers.get("Authorization", "")
    if not bridge_id or not auth.startswith("Bearer "):
        raise AuthDenied("missing credentials")
    return bridge_id, auth[len("Bearer "):]


@web.middleware
async def _errors(request, handler):
    try:
        return await handler(request)
    except AuthDenied as exc:
        log.warning("rejected %s from %s: %s", request.path, request.remote, exc)
        return web.json_response({"error": "unauthorized"}, status=401)
    except (ValueError, KeyError, TypeError) as exc:
        return web.json_response({"error": f"bad request: {exc}"}, status=400)


def build(controller, notify=None) -> web.Application:
    async def heartbeat(request):
        bridge_id, secret = _creds(request)
        state = (await request.json())["state"]
        if state not in REPORTABLE_STATES:
            raise ValueError(f"state {state!r} can't be reported")
        controller.heartbeat(bridge_id, secret, state)
        return web.json_response({"ok": True})

    async def commands(request):
        bridge_id, secret = _creds(request)
        return web.json_response({"commands": controller.take_commands(bridge_id, secret)})

    async def event(request):
        bridge_id, secret = _creds(request)
        body = await request.json()
        result = body.get("result", "completed")
        if result not in RESULTS:
            raise ValueError(f"unknown result {result!r}")
        handle = controller.report(bridge_id, secret, int(body["call_id"]), body["event"], result)
        if handle is not None and notify is not None:
            await notify(handle, body["event"], result)
        return web.json_response({"ok": True, "known": handle is not None})

    async def health(request):
        return web.json_response({"ok": True})

    app = web.Application(middlewares=[_errors], client_max_size=4096)
    app.router.add_post("/v1/heartbeat", heartbeat)
    app.router.add_get("/v1/commands", commands)
    app.router.add_post("/v1/events", event)
    app.router.add_get("/healthz", health)
    return app
