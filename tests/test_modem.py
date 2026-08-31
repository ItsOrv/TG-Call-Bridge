import pytest

from bridge_agent.modem import Modem, ModemError


class FakePort:
    def __init__(self, responses):
        self._responses = list(responses)
        self.written = []

