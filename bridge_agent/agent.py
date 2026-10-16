import logging
import time

from bot import gateways
from bridge_agent.modem import ModemError

log = logging.getLogger("bridge-agent")

BACKOFF_START = 2
BACKOFF_MAX = 60


class NotAnswered(Exception):
    pass


class BridgeAgent:
    """Keeps the local SIM in a known state and reports health upstream.

    `control` needs heartbeat(bridge_id, secret, state) and poll(bridge_id); both
    may raise to signal the control plane is unreachable.
    """

    def __init__(self, bridge_id: str, secret: str, modem, control, max_call_seconds: int = 600):
        self.bridge_id = bridge_id
        self.secret = secret
        self.modem = modem
        self.control = control
        self.max_call_seconds = max_call_seconds
        self.state = gateways.OFFLINE
        self.backoff = BACKOFF_START
        self.call_started_at = None

    def _set(self, target: str) -> None:
        self.state = gateways.transition(self.state, target)

    def connect(self) -> bool:
        if not self.modem.ping():
            log.warning("modem not responding")
            return False
        try:
            self.control.heartbeat(self.bridge_id, self.secret, gateways.IDLE)
        except Exception as exc:
            log.warning("control plane unreachable: %s", exc)
            return False
        self._set(gateways.IDLE)
        self.backoff = BACKOFF_START
        return True

    def next_backoff(self) -> int:
        current = self.backoff
        self.backoff = min(self.backoff * 2, BACKOFF_MAX)
        return current

    def dial(self, number: str) -> bool:
        self._set(gateways.DIALING)
        try:
            self.modem.dial(number)
        except ModemError as exc:
            log.warning("dial failed: %s", exc)
            self._set(gateways.FAILED)
            return False
        self.call_started_at = time.monotonic()
        self._set(gateways.IN_CALL)
        return True

    def call_expired(self, now: float | None = None) -> bool:
        if self.call_started_at is None:
            return False
        now = time.monotonic() if now is None else now
        return (now - self.call_started_at) >= self.max_call_seconds

    def hangup(self) -> None:
        try:
            self.modem.hangup()
        except ModemError as exc:
            log.warning("hangup failed, forcing idle: %s", exc)
        self.call_started_at = None
        if self.state in (gateways.IN_CALL, gateways.DIALING, gateways.FAILED):
            self._set(gateways.IDLE)

    def on_connection_lost(self) -> None:
        """Never leave the SIM in an uncontrolled call when the link drops."""
        if self.state in (gateways.DIALING, gateways.IN_CALL):
            self.hangup()
        self.call_started_at = None
        if self.state != gateways.OFFLINE:
            self._set(gateways.OFFLINE)
