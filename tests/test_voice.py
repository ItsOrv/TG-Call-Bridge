import asyncio

import pytest

pytest.importorskip("pytgcalls")

from pytgcalls.exceptions import CallDeclined, CallDiscarded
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

    async def play(self, chat_id, stream, config):
        self.done.append(("play", chat_id, stream, config.timeout))
        if self.play_error:
            raise self.play_error

    record_error = None

    async def record(self, chat_id, stream):
        self.done.append(("record", chat_id, stream))
        if self.record_error:
            raise self.record_error

    async def send_frame(self, chat_id, device, data):
        self.done.append(("send", chat_id, device, len(data)))

    async def leave_call(self, chat_id):
        self.done.append(("leave", chat_id))


def test_wraps_a_real_telethon_client_and_pytgcalls():
    async def build():
        return TelegramVoice(TelegramClient(MemorySession(), 1, "x"))

    assert asyncio.run(build()).calls.__class__.__name__ == "PyTgCalls"


def test_ring_plays_external_mono_48k_and_records():
    calls = SpyCalls()
    voice = TelegramVoice(object(), calls)
    asyncio.run(voice.ring(42, timeout=30))
    play, record = calls.done
    assert play[0] == "play" and play[1] == 42 and play[3] == 30
    mic = play[2].microphone
    assert (mic.parameters.bitrate, mic.parameters.channels) == (48000, 1)
    assert play[2].camera is None
    assert record[0] == "record" and record[2].microphone.parameters.channels == 1
    assert voice.peer == 42


def test_declined_call_raises_not_answered():
    voice = TelegramVoice(object(), SpyCalls(play_error=CallDeclined(42)))
    with pytest.raises(NotAnswered):
        asyncio.run(voice.ring(42))
    assert voice.peer is None


def test_incoming_frames_reach_the_bridge_only_from_our_peer():
    calls = SpyCalls()
    voice = TelegramVoice(object(), calls)
    got = []
    voice.on_audio = got.append
    voice.peer = 42
    frames_handler = calls.handlers[0][1]
    info = Frame.Info()
    asyncio.run(frames_handler(None, StreamFrames(42, Direction.INCOMING, Device.MICROPHONE, [Frame(1, b"ab", info)])))
    asyncio.run(frames_handler(None, StreamFrames(99, Direction.INCOMING, Device.MICROPHONE, [Frame(1, b"zz", info)])))
    asyncio.run(frames_handler(None, StreamFrames(42, Direction.INCOMING, Device.CAMERA, [Frame(1, b"vv", info)])))
    assert got == [b"ab"]


def test_filters_match_real_updates():
    calls = SpyCalls()
    TelegramVoice(object(), calls)
    frame_filter, left_filter = calls.handlers[0][0], calls.handlers[1][0]
    incoming = StreamFrames(42, Direction.INCOMING, Device.MICROPHONE, [])
    outgoing = StreamFrames(42, Direction.OUTGOING, Device.MICROPHONE, [])
    assert asyncio.run(frame_filter(None, incoming))
    assert not asyncio.run(frame_filter(None, outgoing))
    assert asyncio.run(left_filter(None, ChatUpdate(42, ChatUpdate.Status.DISCARDED_CALL)))
    assert not asyncio.run(left_filter(None, ChatUpdate(42, ChatUpdate.Status.INCOMING_CALL)))


def test_remote_hangup_fires_callback_and_send_is_a_noop_after():
    calls = SpyCalls()
    voice = TelegramVoice(object(), calls)
    ended = []

    async def on_hangup():
        ended.append(True)

    voice.on_hangup = on_hangup
    voice.peer = 42
    asyncio.run(voice.send(bytes(960)))
    asyncio.run(calls.handlers[1][1](None, ChatUpdate(42, ChatUpdate.Status.DISCARDED_CALL)))
    asyncio.run(voice.send(bytes(960)))
    assert ended == [True]
    assert [d[0] for d in calls.done] == ["send"]


def test_caller_dropping_while_connecting_is_not_answered():
    voice = TelegramVoice(object(), SpyCalls(play_error=CallDiscarded(42)))
    with pytest.raises(NotAnswered):
        asyncio.run(voice.ring(42))


def test_record_failure_leaves_the_telegram_call():
    calls = SpyCalls()
    calls.record_error = RuntimeError("boom")
    voice = TelegramVoice(object(), calls)
    with pytest.raises(RuntimeError):
        asyncio.run(voice.ring(42))
    assert calls.done[-1] == ("leave", 42) and voice.peer is None
