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
