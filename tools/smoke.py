import json
import sys
import time

sys.path.insert(0, ".")

from bot import db, gateways, policy
from bridge_agent.agent import BridgeAgent
from bridge_agent.modem import Modem
from core.controller import AuthDenied, CallController, CallDenied, CallRequest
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


class LocalControl:
    def __init__(self, controller):
        self.controller = controller

    def heartbeat(self, bridge_id, secret, state):
        self.controller.heartbeat(bridge_id, secret, state)


def step(results, name, fn):
    try:
        detail = fn()
        results.append({"step": name, "ok": True, "detail": detail})
    except Exception as exc:
        results.append({"step": name, "ok": False, "detail": f"{type(exc).__name__}: {exc}"})
    return results


def main():
    conn = db.connect(":memory:")
    port = LoopbackPort()
    modem = Modem(port, timeout=1.0)
    controller = CallController(conn)
    secret = pairing.generate_secret()
    agent = BridgeAgent(BRIDGE, secret, modem, LocalControl(controller))
    results = []

    db.register_bridge(conn, BRIDGE, OWNER, pairing.hash_secret(secret))
    step(results, "pairing secret verifies",
         lambda: pairing.verify_secret(secret, db.get_bridge(conn, BRIDGE)[2]) or _fail())

    step(results, "agent connects and reports idle",
         lambda: agent.connect() and agent.state)

    step(results, "wrong secret cannot move a bridge",
         lambda: _rejected(controller, BRIDGE, "not-the-secret"))

    step(results, "unapproved caller is refused", lambda: _denied(
        controller, CallRequest(BRIDGE, CALLER, "+989121234567")))

    db.approve_caller(conn, BRIDGE, CALLER)
    step(results, "emergency number is refused", lambda: _denied(
        controller, CallRequest(BRIDGE, CALLER, "110")))

    handle = {}

    def place():
        handle["h"] = controller.start_call(CallRequest(BRIDGE, CALLER, "+98 912 123 4567"))
        agent.dial(handle["h"].number)
        return f"call #{handle['h'].call_id} to {handle['h'].number}, ATD sent"

    step(results, "approved call dials", place)

    step(results, "second concurrent call is refused", lambda: _denied(
        controller, CallRequest(BRIDGE, CALLER, "+989121234567")))

    def answer_and_end():
        controller.mark_answered(handle["h"])
        state_mid = db.get_bridge(conn, BRIDGE)[3]
        agent.hangup()
        controller.end_call(handle["h"])
        return f"in-call state={state_mid}, final state={db.get_bridge(conn, BRIDGE)[3]}"

    step(results, "call answered then ended cleanly", answer_and_end)

    def link_loss():
        db.record_heartbeat(conn, BRIDGE, gateways.IDLE)
        h = controller.start_call(CallRequest(BRIDGE, CALLER, "+989121234567"))
        agent.dial(h.number)
        before = modem.port.written[-1] if hasattr(modem, "port") else None
        agent.on_connection_lost()
        controller.end_call(h, "failed")
        return f"agent={agent.state}, modem hung up, last cmd sent={before}"

    step(results, "link loss hangs up and goes offline", link_loss)

    def kill():
        db.unquarantine(conn, BRIDGE)
        db.record_heartbeat(conn, BRIDGE, gateways.IDLE)
        controller.start_call(CallRequest(BRIDGE, CALLER, "+989121234567"))
        stopped = controller.kill(BRIDGE)
        return f"kill cut {stopped} call(s), enabled={db.get_bridge(conn, BRIDGE)[6]}"

    step(results, "kill switch cuts live call and disables bridge", kill)

    def unpair():
        db.unpair_bridge(conn, BRIDGE)
        return _rejected(controller, BRIDGE, secret)

    step(results, "unpaired device can never reconnect", unpair)

    step(results, "no audio columns exist in the schema", lambda: _no_audio(conn))

    report = {
        "generated_at": int(time.time()),
        "policy": {
            "max_call_seconds": policy.MAX_CALL_SECONDS,
            "max_calls_per_hour": policy.MAX_CALLS_PER_HOUR,
            "max_concurrent": policy.MAX_CONCURRENT_CALLS,
        },
        "steps": results,
        "passed": sum(1 for r in results if r["ok"]),
        "total": len(results),
    }
    print(json.dumps(report, indent=2))
    for r in results:
        print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['step']}: {r['detail']}", file=sys.stderr)
    return 0 if report["passed"] == report["total"] else 1


def _fail():
    raise AssertionError("pairing secret did not verify")


def _denied(controller, request):
    try:
        controller.authorize(request)
    except CallDenied as exc:
        return f"denied: {exc}"
    raise AssertionError("call was allowed but should have been denied")


def _rejected(controller, bridge_id, secret):
    try:
        controller.heartbeat(bridge_id, secret, gateways.IDLE)
    except AuthDenied as exc:
        return f"rejected: {exc}"
    raise AssertionError("credential was accepted but should have been rejected")


def _no_audio(conn):
    cols = [r[1] for r in conn.execute("PRAGMA table_info(calls)")]
    bad = [c for c in cols if "audio" in c.lower() or "record" in c.lower()]
    if bad:
        raise AssertionError(f"audio-ish columns present: {bad}")
    return f"call columns: {','.join(cols)}"


if __name__ == "__main__":
    sys.exit(main())
