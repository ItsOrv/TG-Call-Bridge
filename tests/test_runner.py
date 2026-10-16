import asyncio

from bot import gateways
from bridge_agent.agent import BridgeAgent, NotAnswered
from bridge_agent.control import Unauthorized
from bridge_agent.runner import Runner, parse_proxy


class ScriptedModem:
    def __init__(self, states):
        self.states = list(states)
        self.commands = []
        self.hangups = 0

    def ping(self):
        return True
