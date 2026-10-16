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


def test_serial_reads_until_a_full_chunk():
    link = SerialPcm(FakeSerial([b"\x01" * 100, b"", b"\x02" * 220]))
    assert link.read(320) == b"\x01" * 100 + b"\x02" * 220


def test_serial_gives_up_when_the_port_goes_quiet():
    link = SerialPcm(FakeSerial([b"\x01" * 10]))
    assert link.read(320) == b""

