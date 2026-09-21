import logging
import time

from bot import gateways
from bridge_agent.modem import ModemError

log = logging.getLogger("bridge-agent")

BACKOFF_START = 2
