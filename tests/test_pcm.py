import sys

import pytest

from bridge_agent.pcm import PipePcm, SerialPcm, alsa_commands, open_link


class FakeSerial:
    def __init__(self, reads):
        self.reads = list(reads)
