import json
import sys
import time

sys.path.insert(0, ".")

from bot import db, gateways, policy
from bridge_agent.agent import BridgeAgent
from bridge_agent.modem import Modem
