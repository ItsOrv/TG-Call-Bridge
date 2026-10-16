from collections import defaultdict
from dataclasses import dataclass

from bot import db, gateways, policy
from pairing import pairing


FAULT_RESULTS = {"failed"}
EVENTS = {"answered", "ended"}


class CallDenied(Exception):
    pass


class AuthDenied(Exception):
    pass


@dataclass
class CallRequest:
    bridge_id: str
    caller_id: int
    number: str


@dataclass
class CallHandle:
    call_id: int
    bridge_id: str
    number: str
    caller_id: int = 0


class CallController:
    """Transport-neutral call rules.

    The Telegram bot is one adapter over this; a Matrix or SIP adapter
    would reuse it unchanged.
    """

    def __init__(self, conn):
        self.conn = conn
        self.outbox = defaultdict(list)

    def authenticate(self, bridge_id: str, secret: str):
        bridge = db.get_bridge(self.conn, bridge_id)
        if bridge is None:
            raise AuthDenied(f"no such bridge: {bridge_id}")
        if not pairing.verify_secret(secret, bridge[2]):
            raise AuthDenied("bridge credential rejected")
        return bridge

    def heartbeat(self, bridge_id: str, secret: str, state: str) -> None:
        self.authenticate(bridge_id, secret)
        db.record_heartbeat(self.conn, bridge_id, state)

    def authorize(self, request: CallRequest) -> str:
        bridge = db.get_bridge(self.conn, request.bridge_id)
        if bridge is None:
            raise CallDenied(f"no such bridge: {request.bridge_id}")

        _, _, _, state, last_heartbeat, _, enabled = bridge

        if not enabled:
            raise CallDenied("this bridge is disabled by its owner")

        if not db.is_approved(self.conn, request.bridge_id, request.caller_id):
            raise CallDenied("you're not approved to call through this bridge")

        try:
            number = policy.check_destination(request.number)
        except policy.PolicyError as exc:
            raise CallDenied(str(exc)) from exc

        effective = gateways.effective_state(state, last_heartbeat)
        if effective == gateways.QUARANTINED:
            raise CallDenied("bridge is quarantined after repeated failures")
        if effective == gateways.OFFLINE:
            raise CallDenied("bridge is offline")
        if effective != gateways.IDLE:
            raise CallDenied(f"bridge is busy ({effective})")

        try:
            policy.check_concurrency(db.active_call_count(self.conn, request.bridge_id))
            policy.check_rate(
                db.recent_call_count(self.conn, request.bridge_id, request.caller_id)
            )
        except policy.PolicyError as exc:
            raise CallDenied(str(exc)) from exc

        return number

    def start_call(self, request: CallRequest) -> CallHandle:
        number = self.authorize(request)
        call_id = db.log_call_requested(
            self.conn, request.bridge_id, request.caller_id, number
        )
        db.set_state(self.conn, request.bridge_id, gateways.DIALING)
        db.log_call_dialing(self.conn, call_id)
        self.outbox[request.bridge_id].append(
            {"type": "dial", "call_id": call_id, "number": number, "caller_id": request.caller_id}
        )
        return CallHandle(call_id, request.bridge_id, number, request.caller_id)

    def take_commands(self, bridge_id: str, secret: str) -> list:
        self.authenticate(bridge_id, secret)
        commands = self.outbox.pop(bridge_id, [])
        return [c for c in commands if c["type"] != "dial" or self.open_call(bridge_id, c["call_id"])]

    def open_call(self, bridge_id: str, call_id: int):
        row = db.get_call(self.conn, call_id)
        if row is None or row[1] != bridge_id or row[5] is not None:
            return None
        return CallHandle(row[0], row[1], row[3], row[2])

    def report(self, bridge_id: str, secret: str, call_id: int, event: str, result: str = "completed"):
        self.authenticate(bridge_id, secret)
        if event not in EVENTS:
            raise ValueError(f"unknown event: {event}")
        handle = self.open_call(bridge_id, call_id)
        if handle is None:
            return None
        if event == "answered":
            self.mark_answered(handle)
        else:
            self.end_call(handle, result)
        return handle

    def hangup(self, bridge_id: str) -> int:
        calls = db.open_calls(self.conn, bridge_id)
        for call_id, _, _ in calls:
            db.log_call_end(self.conn, call_id, "hungup")
        if calls:
            self._send_hangup(bridge_id)
            db.set_state(self.conn, bridge_id, gateways.IDLE)
        return len(calls)

    def _send_hangup(self, bridge_id: str) -> None:
        self.outbox[bridge_id] = [c for c in self.outbox[bridge_id] if c["type"] != "dial"]
        self.outbox[bridge_id].append({"type": "hangup"})

    def mark_answered(self, handle: CallHandle) -> None:
        db.set_state(self.conn, handle.bridge_id, gateways.IN_CALL)
        db.log_call_answered(self.conn, handle.call_id)
        db.clear_failures(self.conn, handle.bridge_id)

    def end_call(self, handle: CallHandle, result: str = "completed") -> None:
        db.log_call_end(self.conn, handle.call_id, result)
        if result not in FAULT_RESULTS:
            db.set_state(self.conn, handle.bridge_id, gateways.IDLE)
            return
        failures = db.bump_failures(self.conn, handle.bridge_id)
        if gateways.should_quarantine(failures):
            db.set_state(self.conn, handle.bridge_id, gateways.QUARANTINED)
        else:
            db.set_state(self.conn, handle.bridge_id, gateways.IDLE)

    def kill(self, bridge_id: str) -> int:
        stopped = 0
        for call_id, _, _ in db.open_calls(self.conn, bridge_id):
            db.log_call_end(self.conn, call_id, "killed")
            stopped += 1
        self._send_hangup(bridge_id)
        db.set_enabled(self.conn, bridge_id, False)
        db.set_state(self.conn, bridge_id, gateways.QUARANTINED)
        return stopped
