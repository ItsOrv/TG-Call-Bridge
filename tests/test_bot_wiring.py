import asyncio

import aiohttp

from bot import bot as botmod
from core.controller import CallHandle


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))
