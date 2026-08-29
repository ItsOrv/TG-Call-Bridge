import time


class ModemError(Exception):
    pass


class Modem:
    """AT-command wrapper over a serial connection to a GSM modem.

    `port` just needs .write(bytes) and .readline() -> bytes, so tests
    can swap in a fake without a real modem attached.
    """

    def __init__(self, port, timeout: float = 5.0):
        self.port = port
        self.timeout = timeout
