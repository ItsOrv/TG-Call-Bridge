import asyncio
import logging
import os
import time
from urllib.parse import urlparse

from bridge_agent.agent import NotAnswered
from bridge_agent.audio import AudioBridge
from bridge_agent.control import Unauthorized

log = logging.getLogger("bridge-agent")


class Runner:
    def __init__(self, agent, control, voice, open_audio, audio_on=(), audio_off=(),
                 poll_interval=1.0, heartbeat_interval=30.0, monitor_interval=0.5,
                 ring_timeout=45, answer_timeout=60, max_poll_failures=10, modem_rate=8000):
        self.agent = agent
        self.control = control
        self.voice = voice
        self.open_audio = open_audio
        self.audio_on = list(audio_on)
