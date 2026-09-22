import logging
import time

from bot import gateways
from bridge_agent.modem import ModemError

log = logging.getLogger("bridge-agent")

BACKOFF_START = 2
BACKOFF_MAX = 60


class BridgeAgent:
    """Keeps the local SIM in a known state and reports health upstream.

    `control` needs heartbeat(bridge_id, state) and poll(bridge_id); both may
    raise to signal the control plane is unreachable.
