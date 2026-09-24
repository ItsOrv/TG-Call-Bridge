from bot import gateways
from bridge_agent.agent import BridgeAgent
from bridge_agent.modem import ModemError


class FakeModem:
    def __init__(self, alive=True, dial_fails=False):
        self.alive = alive
        self.dial_fails = dial_fails
        self.hangups = 0

    def ping(self):
        return self.alive

    def dial(self, number):
        if self.dial_fails:
            raise ModemError("no carrier")

    def hangup(self):
        self.hangups += 1


class FakeControl:
    def __init__(self, reachable=True):
        self.reachable = reachable
        self.beats = []

