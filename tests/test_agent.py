from bot import gateways
from bridge_agent.agent import BridgeAgent
from bridge_agent.modem import ModemError


class FakeModem:
    def __init__(self, alive=True, dial_fails=False):
        self.alive = alive
        self.dial_fails = dial_fails
        self.hangups = 0

    def ping(self):
        return self.alive

    def dial(self, number):
        if self.dial_fails:
            raise ModemError("no carrier")

    def hangup(self):
        self.hangups += 1


class FakeControl:
    def __init__(self, reachable=True):
        self.reachable = reachable
        self.beats = []

    def heartbeat(self, bridge_id, secret, state):
        if not self.reachable:
            raise OSError("network down")
        self.beats.append((bridge_id, state))


def make_agent(**kw):
    modem = kw.pop("modem", FakeModem())
    control = kw.pop("control", FakeControl())
    return BridgeAgent("b1", "s3cret", modem, control, **kw), modem, control


def test_connect_goes_idle():
    agent, _, control = make_agent()
    assert agent.connect() is True
    assert agent.state == gateways.IDLE
    assert control.beats == [("b1", gateways.IDLE)]


def test_connect_fails_when_modem_dead():
    agent, _, _ = make_agent(modem=FakeModem(alive=False))
    assert agent.connect() is False
    assert agent.state == gateways.OFFLINE


def test_connect_fails_when_control_unreachable():
    agent, _, _ = make_agent(control=FakeControl(reachable=False))
    assert agent.connect() is False
    assert agent.state == gateways.OFFLINE


def test_backoff_grows_and_caps():
    agent, _, _ = make_agent()
    seen = [agent.next_backoff() for _ in range(8)]
    assert seen[0] == 2
    assert seen[1] == 4
    assert max(seen) <= 60
    assert seen[-1] == 60


def test_successful_connect_resets_backoff():
    agent, _, _ = make_agent()
    agent.next_backoff()
    agent.next_backoff()
    agent.connect()
    assert agent.next_backoff() == 2


def test_dial_reaches_in_call():
    agent, _, _ = make_agent()
    agent.connect()
    assert agent.dial("+98912") is True
    assert agent.state == gateways.IN_CALL


def test_failed_dial_lands_in_failed():
    agent, _, _ = make_agent(modem=FakeModem(dial_fails=True))
    agent.connect()
    assert agent.dial("+98912") is False
    assert agent.state == gateways.FAILED


def test_failed_dial_can_recover_to_idle():
    agent, _, _ = make_agent(modem=FakeModem(dial_fails=True))
    agent.connect()
    agent.dial("+98912")
    agent.hangup()
    assert agent.state == gateways.IDLE


def test_call_expires_after_cap():
    agent, _, _ = make_agent(max_call_seconds=600)
    agent.connect()
    agent.dial("+98912")
    start = agent.call_started_at
    assert agent.call_expired(start + 599) is False
    assert agent.call_expired(start + 601) is True


def test_no_expiry_without_a_call():
    agent, _, _ = make_agent()
    agent.connect()
    assert agent.call_expired() is False


def test_connection_loss_hangs_up_active_call():
    agent, modem, _ = make_agent()
    agent.connect()
    agent.dial("+98912")
    agent.on_connection_lost()
    assert modem.hangups == 1
    assert agent.state == gateways.OFFLINE
    assert agent.call_started_at is None


def test_connection_loss_while_idle_does_not_dial_modem():
    agent, modem, _ = make_agent()
    agent.connect()
    agent.on_connection_lost()
    assert modem.hangups == 0
    assert agent.state == gateways.OFFLINE
