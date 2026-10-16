import pytest

from bridge_agent.modem import Modem, ModemError


class FakePort:
    def __init__(self, responses):
        self._responses = list(responses)
        self.written = []

    def write(self, data: bytes) -> None:
        self.written.append(data)

    def readline(self) -> bytes:
        if not self._responses:
            return b""
        return self._responses.pop(0)


def test_dial_sends_atd_with_number():
    port = FakePort([b"OK\r\n"])
    modem = Modem(port)
    modem.dial("+989121234567")
    assert port.written[0] == b"ATD+989121234567;\r"


def test_hangup_sends_chup():
    port = FakePort([b"OK\r\n"])
    modem = Modem(port)
    modem.hangup()
    assert port.written[0] == b"AT+CHUP\r"


def test_error_response_raises():
    port = FakePort([b"ERROR\r\n"])
    modem = Modem(port)
    with pytest.raises(ModemError):
        modem.dial("123")


def test_ping_true_on_ok():
    port = FakePort([b"OK\r\n"])
    modem = Modem(port)
    assert modem.ping() is True


def test_ping_false_on_error():
    port = FakePort([b"ERROR\r\n"])
    modem = Modem(port)
    assert modem.ping() is False


def test_call_state_none_without_calls():
    modem = Modem(FakePort([b"OK\r\n"]))
    assert modem.call_state() is None


def test_call_state_alerting_then_active():
    port = FakePort([
        b'+CLCC: 1,0,3,0,0,"+989121234567",145\r\n', b"OK\r\n",
        b'+CLCC: 1,0,0,0,0,"+989121234567",145\r\n', b"OK\r\n",
    ])
    modem = Modem(port)
    assert modem.call_state() == "alerting"
    assert modem.call_state() == "active"
    assert port.written[0] == b"AT+CLCC\r"


def test_call_state_ignores_data_calls():
    port = FakePort([b'+CLCC: 1,0,0,1,0,"",129\r\n', b"OK\r\n"])
    assert Modem(port).call_state() is None


def test_stale_input_is_flushed_before_a_command():
    class BufferedPort(FakePort):
        flushed = 0

        def reset_input_buffer(self):
            self.flushed += 1

    port = BufferedPort([b"OK\r\n"])
    Modem(port).ping()
    assert port.flushed == 1
