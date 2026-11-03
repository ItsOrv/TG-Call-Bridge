import sys

import pytest

from bridge_agent.pcm import PipePcm, SerialPcm, alsa_commands, open_link


class FakeSerial:
    def __init__(self, reads):
        self.reads = list(reads)
        self.written = []

    def read(self, n):
        return self.reads.pop(0)[:n] if self.reads else b""

    def write(self, data):
        self.written.append(data)


