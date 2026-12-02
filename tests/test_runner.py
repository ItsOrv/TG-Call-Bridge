import asyncio

from bot import gateways
from bridge_agent.agent import BridgeAgent, NotAnswered
from bridge_agent.control import Unauthorized
from bridge_agent.runner import Runner, parse_proxy


class ScriptedModem:
    def __init__(self, states):
        self.states = list(states)
        self.commands = []
        self.hangups = 0

    def ping(self):
        return True

    def dial(self, number):
        self.commands.append(f"ATD{number};")

    def hangup(self):
        self.hangups += 1

    def command(self, cmd):
        self.commands.append(cmd)

    def call_state(self):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]


class FakeControl:
    def __init__(self, batches):
        self.batches = list(batches)
        self.events = []
        self.beats = []

    def heartbeat(self, bridge_id, secret, state):
        self.beats.append(state)

    def poll(self):
        if not self.batches:
            return []
        batch = self.batches.pop(0)
        if isinstance(batch, Exception):
            raise batch
        return batch

    def event(self, call_id, event, result="completed"):
        self.events.append((call_id, event, result))


class FakeVoice:
    def __init__(self, answer=True):
        self.answer = answer
        self.sent = []
        self.rang = []
        self.hung = 0
        self.on_audio = None
        self.on_hangup = None
        self.peer = None

    async def ring(self, user_id, timeout):
        self.rang.append(user_id)
        if not self.answer:
            raise NotAnswered("CallDeclined")
        self.peer = user_id

    async def send(self, frame):
        self.sent.append(len(frame))

    async def hangup(self):
        self.hung += 1
        self.peer = None


class FakeLink:
    def __init__(self, chunks=50, explode_after=None):
        self.chunks = chunks
        self.explode_after = explode_after
        self.written = 0
        self.closed = False

    def read(self, n):
        if self.explode_after is not None:
            self.explode_after -= 1
            if self.explode_after < 0:
                raise OSError("tty went away")
        if self.chunks <= 0:
            import time
            time.sleep(0.01)
            return bytes(n) if not self.closed else b""
        self.chunks -= 1
        return bytes(n)

    def write(self, data):
        self.written += len(data)

    def close(self):
        self.closed = True


DIAL = {"type": "dial", "call_id": 7, "number": "+989121234567", "caller_id": 42}


def make(states, batches, voice=None, link=None, **kw):
    modem = ScriptedModem(states)
    control = FakeControl(batches)
    agent = BridgeAgent("b1", "s", modem, control)
    voice = voice or FakeVoice()
    link = link or FakeLink()
    runner = Runner(agent, control, voice, lambda: link, audio_on=["AT+CPCMREG=1"],
                    audio_off=["AT+CPCMREG=0"], poll_interval=0.01, monitor_interval=0.01,
                    heartbeat_interval=0.05, **kw)
    return runner, agent, modem, control, voice, link


async def drive(runner, until, limit=3.0):
    task = asyncio.create_task(runner.run())
    deadline = asyncio.get_running_loop().time() + limit
    while not until() and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.01)
    runner.stopped.set()
    if runner.call_task:
        await runner.call_task
    await task


def test_full_call_rings_caller_dials_bridges_audio_and_reports():
    states = ["dialing", "alerting"] + ["active"] * 30 + [None]
    runner, agent, modem, control, voice, link = make(states, [[DIAL]])
    asyncio.run(drive(runner, lambda: any(e[1] == "ended" for e in control.events)))
    assert voice.rang == [42]
    assert modem.commands[0] == "ATD+989121234567;"
    assert "AT+CPCMREG=1" in modem.commands and modem.commands[-1] == "AT+CPCMREG=0"
    assert control.events == [(7, "answered", "completed"), (7, "ended", "completed")]
    assert voice.sent and all(n == 960 for n in voice.sent)
    assert link.written > 0 and link.closed
    assert modem.hangups == 1 and voice.hung == 1
    assert agent.state == gateways.IDLE
    assert gateways.IDLE in control.beats


def test_caller_declines_nothing_is_dialed():
    runner, _, modem, control, voice, _ = make([None], [[DIAL]], voice=FakeVoice(answer=False))
    asyncio.run(drive(runner, lambda: control.events))
    assert control.events == [(7, "ended", "declined")]
    assert modem.commands == []


def test_far_end_never_answers():
    runner, _, modem, control, _, link = make(["alerting"], [[DIAL]], answer_timeout=0.1)
    asyncio.run(drive(runner, lambda: control.events))
    assert control.events == [(7, "ended", "no_answer")]
    assert modem.hangups == 1
    assert not link.written


def test_hangup_from_bot_ends_a_live_call():
    runner, _, modem, control, _, _ = make(["active"], [[DIAL]] + [[]] * 20 + [[{"type": "hangup"}]])
    asyncio.run(drive(runner, lambda: any(e[1] == "ended" for e in control.events)))
    assert control.events == [(7, "answered", "completed"), (7, "ended", "completed")]
    assert modem.hangups == 1


def test_caller_hanging_up_on_telegram_ends_the_sim_call():
    voice = FakeVoice()
    runner, _, modem, control, _, _ = make(["active"], [[DIAL]], voice=voice)

    async def go():
        task = asyncio.create_task(drive(runner, lambda: any(e[1] == "ended" for e in control.events)))
        while not control.events:
            await asyncio.sleep(0.01)
        await voice.on_hangup()
        await task

    asyncio.run(go())
    assert control.events[-1] == (7, "ended", "completed")
    assert modem.hangups == 1


def test_call_cap_hangs_up():
    runner, agent, modem, control, _, _ = make(["active"], [[DIAL]])
    agent.max_call_seconds = 0.1
    asyncio.run(drive(runner, lambda: any(e[1] == "ended" for e in control.events)))
    assert control.events[-1] == (7, "ended", "timeout")
    assert modem.hangups == 1


def test_second_dial_while_busy_is_refused():
    other = dict(DIAL, call_id=8)
    runner, _, _, control, _, _ = make(["active"], [[DIAL], [other]] + [[]] * 5 + [[{"type": "hangup"}]])
    asyncio.run(drive(runner, lambda: any(e == (7, "ended", "completed") for e in control.events)))
    assert (8, "ended", "busy") in control.events


def test_unpaired_bridge_cuts_the_call_and_stops():
    runner, _, modem, control, _, _ = make(["active"], [[DIAL]] + [[]] * 10 + [Unauthorized("x")])
    asyncio.run(drive(runner, lambda: runner.stopped.is_set()))
    assert runner.stopped.is_set()
    assert control.events[-1] == (7, "ended", "failed")
    assert modem.hangups == 1


def test_losing_the_control_plane_hangs_up_and_reconnects():
    batches = [[DIAL]] + [[]] * 10 + [OSError("down")] * 3
    runner, agent, modem, control, _, _ = make(["active"], batches, link_timeout=0.02)
    asyncio.run(drive(runner, lambda: modem.hangups == 1 and control.events[-1][1] == "ended"))
    assert modem.hangups == 1
    assert control.events[-1] == (7, "ended", "failed")


def test_parse_proxy():
    assert parse_proxy(None) == {}
    socks = parse_proxy("socks5://u:p@127.0.0.1:1080")["proxy"]
    assert socks["addr"] == "127.0.0.1" and socks["port"] == 1080 and socks["username"] == "u"
    mt = parse_proxy("mtproto://ee1234@proxy.example:443")
    assert mt["proxy"] == ("proxy.example", 443, "ee1234")
    assert mt["connection"].__name__ == "ConnectionTcpMTProxyRandomizedIntermediate"


def test_audio_link_dying_still_hangs_up_the_sim():
    link = FakeLink(explode_after=3)
    runner, agent, modem, control, voice, _ = make(["active"] * 20 + [None], [[DIAL]], link=link)
    asyncio.run(drive(runner, lambda: any(e[1] == "ended" for e in control.events)))
    assert control.events[-1] == (7, "ended", "completed")
    assert modem.hangups == 1 and voice.hung == 1 and link.closed
    assert runner.call is None and agent.state == gateways.IDLE


def test_failed_dial_does_not_wedge_the_bridge():
    class FlakyModem(ScriptedModem):
        def __init__(self):
            super().__init__(["active"] * 5 + [None])
            self.fail_next = True

        def dial(self, number):
            if self.fail_next:
                self.fail_next = False
                from bridge_agent.modem import ModemError
                raise ModemError("+CME ERROR: 30")
            super().dial(number)

    modem = FlakyModem()
    control = FakeControl([[DIAL], [], [], [dict(DIAL, call_id=8)]])
    agent = BridgeAgent("b1", "s", modem, control)
    runner = Runner(agent, control, FakeVoice(), lambda: FakeLink(), poll_interval=0.01,
                    monitor_interval=0.01, heartbeat_interval=0.05)
    asyncio.run(drive(runner, lambda: (8, "ended", "completed") in control.events))
    assert control.events[0] == (7, "ended", "failed")
    assert (8, "answered", "completed") in control.events
    assert (8, "ended", "completed") in control.events
