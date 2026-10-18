import pytest

from bot import db, gateways, policy
from core.controller import AuthDenied, CallController, CallDenied, CallRequest
from pairing import pairing


def setup_bridge(approved=True, state=gateways.IDLE):
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    db.record_heartbeat(conn, "b1", state)
    if approved:
        db.approve_caller(conn, "b1", 42)
    return conn, CallController(conn)


def req(number="+989121234567"):
    return CallRequest(bridge_id="b1", caller_id=42, number=number)


def test_unapproved_caller_denied():
    _, ctl = setup_bridge(approved=False)
    with pytest.raises(CallDenied, match="not approved"):
        ctl.authorize(req())


def test_unknown_bridge_denied():
    _, ctl = setup_bridge()
    with pytest.raises(CallDenied, match="no such bridge"):
        ctl.authorize(CallRequest(bridge_id="nope", caller_id=42, number="+98912"))


def test_emergency_number_denied():
    _, ctl = setup_bridge()
    with pytest.raises(CallDenied, match="emergency"):
        ctl.authorize(req("110"))


def test_offline_bridge_denied():
    conn, ctl = setup_bridge()
    conn.execute("UPDATE bridges SET last_heartbeat = 0 WHERE bridge_id = 'b1'")
    conn.commit()
    with pytest.raises(CallDenied, match="offline"):
        ctl.authorize(req())


def test_busy_bridge_denied():
    conn, ctl = setup_bridge()
    db.record_heartbeat(conn, "b1", gateways.IN_CALL)
    with pytest.raises(CallDenied, match="busy"):
        ctl.authorize(req())


def test_disabled_bridge_denied():
    conn, ctl = setup_bridge()
    db.set_enabled(conn, "b1", False)
    with pytest.raises(CallDenied, match="disabled"):
        ctl.authorize(req())


def test_concurrency_blocks_second_call():
    _, ctl = setup_bridge()
    ctl.start_call(req())
    with pytest.raises(CallDenied):
        ctl.authorize(req())


def test_rate_limit_blocks_after_cap():
    conn, ctl = setup_bridge()
    for _ in range(policy.MAX_CALLS_PER_HOUR):
        handle = ctl.start_call(req())
        ctl.end_call(handle)
        db.record_heartbeat(conn, "b1", gateways.IDLE)
    with pytest.raises(CallDenied, match="rate limit"):
        ctl.authorize(req())


def test_successful_call_lifecycle():
    conn, ctl = setup_bridge()
    handle = ctl.start_call(req())
    assert db.get_bridge(conn, "b1")[3] == gateways.DIALING
    ctl.mark_answered(handle)
    assert db.get_bridge(conn, "b1")[3] == gateways.IN_CALL
    ctl.end_call(handle)
    assert db.get_bridge(conn, "b1")[3] == gateways.IDLE
    assert db.active_call_count(conn, "b1") == 0


def test_repeated_failures_quarantine_bridge():
    conn, ctl = setup_bridge()
    for _ in range(gateways.FAILURE_QUARANTINE_THRESHOLD):
        handle = ctl.start_call(req())
        ctl.end_call(handle, "failed")
        db.record_heartbeat(conn, "b1", gateways.IDLE)
    assert db.get_bridge(conn, "b1")[3] == gateways.QUARANTINED


def test_answer_clears_failure_streak():
    conn, ctl = setup_bridge()
    handle = ctl.start_call(req())
    ctl.end_call(handle, "failed")
    db.record_heartbeat(conn, "b1", gateways.IDLE)
    handle = ctl.start_call(req())
    ctl.mark_answered(handle)
    assert db.get_bridge(conn, "b1")[5] == 0


def test_kill_ends_open_calls_and_disables():
    conn, ctl = setup_bridge()
    ctl.start_call(req())
    assert ctl.kill("b1") == 1
    assert db.active_call_count(conn, "b1") == 0
    assert db.get_bridge(conn, "b1")[6] == 0


def test_start_call_queues_dial_for_the_bridge():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    handle = ctl.start_call(req())
    assert ctl.take_commands("b1", "s") == [
        {"type": "dial", "call_id": handle.call_id, "number": "+989121234567", "caller_id": 42}
    ]
    assert ctl.take_commands("b1", "s") == []


def test_commands_need_the_bridge_secret():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    ctl.start_call(req())
    with pytest.raises(AuthDenied):
        ctl.take_commands("b1", "wrong")


def test_hangup_before_pickup_drops_the_dial():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    ctl.start_call(req())
    assert ctl.hangup("b1") == 1
    assert ctl.take_commands("b1", "s") == [{"type": "hangup"}]
    assert db.get_bridge(conn, "b1")[3] == gateways.IDLE


def test_hangup_with_no_call_sends_nothing():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    assert ctl.hangup("b1") == 0
    assert ctl.take_commands("b1", "s") == []


def test_report_answered_then_ended():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    handle = ctl.start_call(req())
    assert ctl.report("b1", "s", handle.call_id, "answered").caller_id == 42
    assert db.get_bridge(conn, "b1")[3] == gateways.IN_CALL
    ctl.report("b1", "s", handle.call_id, "ended")
    assert db.get_call(conn, handle.call_id)[5] is not None
    assert db.get_bridge(conn, "b1")[3] == gateways.IDLE


def test_report_on_finished_call_is_ignored():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    handle = ctl.start_call(req())
    ctl.hangup("b1")
    assert ctl.report("b1", "s", handle.call_id, "answered") is None


def test_report_cannot_touch_another_bridges_call():
    conn, ctl = setup_bridge()
    db.register_bridge(conn, "b2", owner_id=1, secret_hash=pairing.hash_secret("t"))
    handle = ctl.start_call(req())
    assert ctl.report("b2", "t", handle.call_id, "ended", "failed") is None
    assert db.get_call(conn, handle.call_id)[5] is None


def test_no_answer_does_not_count_toward_quarantine():
    conn, ctl = setup_bridge()
    for _ in range(gateways.FAILURE_QUARANTINE_THRESHOLD):
        ctl.end_call(ctl.start_call(req()), "no_answer")
        db.record_heartbeat(conn, "b1", gateways.IDLE)
    assert db.get_bridge(conn, "b1")[3] == gateways.IDLE
    assert db.get_bridge(conn, "b1")[5] == 0


def test_kill_tells_the_bridge_to_hang_up():
    conn, ctl = setup_bridge()
    db.rotate_secret(conn, "b1", pairing.hash_secret("s"))
    ctl.start_call(req())
    ctl.kill("b1")
    assert ctl.take_commands("b1", "s") == [{"type": "hangup"}]
