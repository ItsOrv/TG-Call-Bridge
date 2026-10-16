import logging

from pytgcalls import PyTgCalls, filters
from pytgcalls.exceptions import CallBusy, CallDeclined, TimedOutAnswer
from pytgcalls.types import (
    CallConfig,
    ChatUpdate,
    Device,
    Direction,
    ExternalMedia,
    MediaStream,
    RecordStream,
)
from pytgcalls.types.raw import AudioParameters
from telethon import TelegramClient

from bridge_agent.audio import TELEGRAM_RATE

log = logging.getLogger("bridge-agent.voice")

AUDIO_DEVICES = (Device.MICROPHONE, Device.SPEAKER)


class NotAnswered(Exception):
    pass


class TelegramVoice:
    def __init__(self, client, calls=None):
        self.client = client
        self.calls = calls or PyTgCalls(client)
        self.peer = None
