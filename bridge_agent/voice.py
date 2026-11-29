import logging

from pytgcalls import PyTgCalls, filters
from pytgcalls.exceptions import CallBusy, CallDeclined, CallDiscarded, TimedOutAnswer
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

from bridge_agent.agent import NotAnswered
from bridge_agent.audio import TELEGRAM_RATE

log = logging.getLogger("bridge-agent.voice")

AUDIO_DEVICES = (Device.MICROPHONE, Device.SPEAKER)


class TelegramVoice:
    def __init__(self, client, calls=None):
        self.client = client
        self.calls = calls or PyTgCalls(client)
        self.peer = None
        self.on_audio = None
        self.on_hangup = None
        self.calls.on_update(filters.stream_frame(directions=Direction.INCOMING))(self._frames)
        self.calls.on_update(filters.chat_update(ChatUpdate.Status.LEFT_CALL))(self._left)

    @classmethod
    def create(cls, api_id: int, api_hash: str, session: str, proxy=None):
        return cls(TelegramClient(session, api_id, api_hash, proxy=proxy))

    async def start(self) -> None:
        await self.client.start()
        await self.calls.start()

    async def ring(self, user_id: int, timeout: int = 45) -> None:
        params = AudioParameters(TELEGRAM_RATE, 1)
        try:
            await self.calls.play(
                user_id,
                MediaStream(ExternalMedia.AUDIO, params, video_flags=MediaStream.Flags.IGNORE),
                config=CallConfig(timeout=timeout),
            )
        except (CallDeclined, CallBusy, CallDiscarded, TimedOutAnswer) as exc:
            raise NotAnswered(type(exc).__name__) from exc
        self.peer = user_id
        try:
            await self.calls.record(user_id, RecordStream(audio=True, audio_parameters=params))
        except Exception:
            await self.hangup()
            raise
        if self.peer is None:
            raise NotAnswered("hung up while connecting")

    async def send(self, frame: bytes) -> None:
        if self.peer is not None:
            await self.calls.send_frame(self.peer, Device.MICROPHONE, frame)

    async def hangup(self) -> None:
        peer, self.peer = self.peer, None
        if peer is not None:
            try:
                await self.calls.leave_call(peer)
            except Exception as exc:
                log.warning("leave_call failed: %s", exc)

    async def _frames(self, _, update) -> None:
        if update.chat_id != self.peer or update.device not in AUDIO_DEVICES or not self.on_audio:
            return
        for frame in update.frames:
            self.on_audio(frame.frame)

    async def _left(self, _, update) -> None:
        if update.chat_id != self.peer:
            return
        self.peer = None
        if self.on_hangup:
            await self.on_hangup()
