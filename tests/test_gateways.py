import pytest

from bot import gateways as gw


def test_legal_call_lifecycle():
    state = gw.OFFLINE
    state = gw.transition(state, gw.IDLE)
    state = gw.transition(state, gw.DIALING)
    state = gw.transition(state, gw.IN_CALL)
    state = gw.transition(state, gw.IDLE)
    assert state == gw.IDLE


def test_illegal_transition_rejected():
    with pytest.raises(gw.StateError):
        gw.transition(gw.OFFLINE, gw.IN_CALL)
    with pytest.raises(gw.StateError):
        gw.transition(gw.IDLE, gw.IN_CALL)


def test_dialing_can_fail():
    assert gw.transition(gw.DIALING, gw.FAILED) == gw.FAILED
    assert gw.transition(gw.FAILED, gw.IDLE) == gw.IDLE


def test_stale_heartbeat_reads_as_offline():
    now = 10_000
    fresh = now - 10
    stale = now - (gw.HEARTBEAT_TIMEOUT + 1)
    assert gw.effective_state(gw.IDLE, fresh, now) == gw.IDLE
    assert gw.effective_state(gw.IDLE, stale, now) == gw.OFFLINE


def test_quarantine_survives_fresh_heartbeat():
    now = 10_000
    assert gw.effective_state(gw.QUARANTINED, now - 1, now) == gw.QUARANTINED


def test_availability_requires_idle_and_fresh():
    now = 10_000
    assert gw.is_available(gw.IDLE, now - 5, now) is True
    assert gw.is_available(gw.IN_CALL, now - 5, now) is False
    assert gw.is_available(gw.IDLE, now - 500, now) is False


def test_quarantine_threshold():
    assert gw.should_quarantine(gw.FAILURE_QUARANTINE_THRESHOLD - 1) is False
    assert gw.should_quarantine(gw.FAILURE_QUARANTINE_THRESHOLD) is True
