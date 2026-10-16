import asyncio

from aiohttp.test_utils import TestClient, TestServer

from bot import api, db, gateways
from core.controller import CallController, CallRequest
from pairing import pairing

AUTH = {"X-Bridge-Id": "b1", "Authorization": "Bearer s"}


def setup():
