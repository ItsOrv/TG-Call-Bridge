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
    app = FakeApp()
    notify = botmod.notifier(app)
    handle = CallHandle(7, "b1", "+989121234567", 42)
    asyncio.run(notify(handle, "answered", "completed"))
    asyncio.run(notify(handle, "ended", "declined"))
    assert app.bot.sent[0] == (42, "call #7 to +989121234567 — answered, you're connected")
    assert "didn't pick up" in app.bot.sent[1][1]


def test_notify_failure_does_not_raise():
    class Broken(FakeBot):
        async def send_message(self, chat_id, text):
            raise RuntimeError("blocked by user")

    app = FakeApp()
    app.bot = Broken()
    asyncio.run(botmod.notifier(app)(CallHandle(1, "b1", "+98912", 42), "ended", "completed"))


def test_api_server_starts_and_stops(monkeypatch):
    monkeypatch.setattr(botmod, "API_HOST", "127.0.0.1")
    monkeypatch.setattr(botmod, "API_PORT", 18977)
    app = FakeApp()

    async def go():
        await botmod.start_api(app)
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get("http://127.0.0.1:18977/healthz") as r:
                    return r.status
        finally:
            await botmod.stop_api(app)

    assert asyncio.run(go()) == 200
