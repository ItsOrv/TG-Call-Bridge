import time

OFFLINE = "offline"
IDLE = "idle"
DIALING = "dialing"
IN_CALL = "in_call"
FAILED = "failed"
QUARANTINED = "quarantined"

HEARTBEAT_TIMEOUT = 90
FAILURE_QUARANTINE_THRESHOLD = 3

_ALLOWED = {
    OFFLINE: {IDLE, QUARANTINED},
    IDLE: {DIALING, OFFLINE, QUARANTINED},
    DIALING: {IN_CALL, FAILED, IDLE, OFFLINE, QUARANTINED},
    IN_CALL: {IDLE, FAILED, OFFLINE, QUARANTINED},
    FAILED: {IDLE, OFFLINE, QUARANTINED},
    QUARANTINED: {IDLE, OFFLINE},
}


class StateError(Exception):
    pass


def can_transition(current: str, target: str) -> bool:
    return target in _ALLOWED.get(current, set())


def transition(current: str, target: str) -> str:
    if not can_transition(current, target):
        raise StateError(f"illegal transition {current} -> {target}")
    return target

