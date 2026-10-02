import json
import sys
import time

sys.path.insert(0, ".")

from bot import db, gateways, policy
from bridge_agent.agent import BridgeAgent
from bridge_agent.modem import Modem
from core.controller import CallController, CallDenied, CallRequest
from pairing import pairing

OWNER = 1
CALLER = 42
BRIDGE = "demo"


class LoopbackPort:
    def __init__(self):
        self.written = []

    def write(self, data):
        self.written.append(data)

    def readline(self):
        return b"OK\r\n"

