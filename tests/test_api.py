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
