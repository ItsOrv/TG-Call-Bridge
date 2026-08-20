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
