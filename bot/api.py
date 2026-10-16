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
