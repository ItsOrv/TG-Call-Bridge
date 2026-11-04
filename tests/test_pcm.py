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


def test_pipe_link_moves_real_bytes(tmp_path):
    out = tmp_path / "played.raw"
    capture = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(bytes(range(256)) * 5)"]
    playback = [sys.executable, "-c", f"import sys; open({str(out)!r}, 'wb').write(sys.stdin.buffer.read())"]
    link = PipePcm(capture, playback)
    first = link.read(320)
    assert first == (bytes(range(256)) * 2)[:320]
    assert link.read(320) and link.read(320) and link.read(320)
    assert link.read(320) == b""
    link.write(b"\x05" * 640)
    link.playback.stdin.close()
    link.playback.wait(5)
    assert out.read_bytes() == b"\x05" * 640
    link.close()


def test_alsa_commands_are_raw_mono_s16():
