import asyncio

import aiohttp

from bot import bot as botmod
from core.controller import CallHandle


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))


class FakeApp:
    def __init__(self):
        self.bot = FakeBot()
        self.bot_data = {"controller": object()}


def test_caller_is_told_about_each_event():
