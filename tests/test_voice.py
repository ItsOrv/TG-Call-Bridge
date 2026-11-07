import asyncio

import pytest

pytest.importorskip("pytgcalls")

from pytgcalls.exceptions import CallDeclined
from pytgcalls.types import ChatUpdate, Device, Direction, StreamFrames
from pytgcalls.types.stream.frame import Frame
from telethon import TelegramClient
from telethon.sessions import MemorySession

from bridge_agent.voice import NotAnswered, TelegramVoice


class SpyCalls:
    def __init__(self, play_error=None):
        self.handlers = []
        self.done = []
        self.play_error = play_error

    def on_update(self, flt):
        def deco(fn):
            self.handlers.append((flt, fn))
            return fn
        return deco
