from bot import gateways
from bridge_agent.agent import BridgeAgent
from bridge_agent.modem import ModemError


class FakeModem:
    def __init__(self, alive=True, dial_fails=False):
        self.alive = alive
        self.dial_fails = dial_fails
        self.hangups = 0
