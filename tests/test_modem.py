import pytest

from bridge_agent.modem import Modem, ModemError


class FakePort:
    def __init__(self, responses):
        self._responses = list(responses)
        self.written = []

    def write(self, data: bytes) -> None:
        self.written.append(data)

    def readline(self) -> bytes:
        if not self._responses:
            return b""
        return self._responses.pop(0)


def test_dial_sends_atd_with_number():
