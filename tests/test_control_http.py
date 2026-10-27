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

