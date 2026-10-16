import re
import time


class ModemError(Exception):
    pass


CALL_STATES = {
    "0": "active",
    "1": "held",
    "2": "dialing",
    "3": "alerting",
    "4": "incoming",
    "5": "waiting",
}

_CLCC = re.compile(r"\+CLCC:\s*\d+,\s*(\d),\s*(\d),\s*(\d)")


class Modem:
    """AT-command wrapper over a serial connection to a GSM modem.

    `port` just needs .write(bytes) and .readline() -> bytes, so tests
    can swap in a fake without a real modem attached.
    """

    def __init__(self, port, timeout: float = 5.0):
        self.port = port
        self.timeout = timeout

    def _send(self, command: str) -> str:
        if hasattr(self.port, "reset_input_buffer"):
            self.port.reset_input_buffer()
        self.port.write((command + "\r").encode("ascii"))
        return self._read_response()

    def _read_response(self) -> str:
        lines = []
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            line = self.port.readline().decode("ascii", errors="ignore").strip()
            if not line:
                continue
            lines.append(line)
            if line in ("OK", "ERROR") or line.startswith("+CME ERROR") or line.startswith("NO CARRIER"):
                break
        response = "\n".join(lines)
        if "ERROR" in response:
            raise ModemError(response or "no response from modem")
        return response

    def dial(self, number: str) -> None:
        self._send(f"ATD{number};")

    def answer(self) -> None:
        self._send("ATA")

    def hangup(self) -> None:
        self._send("AT+CHUP")

    def command(self, command: str) -> str:
        return self._send(command)

    def call_state(self) -> str | None:
        for line in self._send("AT+CLCC").splitlines():
            m = _CLCC.match(line)
            if m and m.group(3) == "0":
                return CALL_STATES.get(m.group(2))
        return None

    def ping(self) -> bool:
        try:
            self._send("AT")
            return True
        except ModemError:
            return False
