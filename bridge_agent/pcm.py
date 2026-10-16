import subprocess


class SerialPcm:
    def __init__(self, port, max_empty_reads: int = 5):
        self.port = port
        self.max_empty_reads = max_empty_reads

    def read(self, n: int) -> bytes:
        out = bytearray()
        empty = 0
        while len(out) < n and empty < self.max_empty_reads:
            got = self.port.read(n - len(out))
            if not got:
                empty += 1
                continue
            out += got
        return bytes(out) if len(out) == n else b""

    def write(self, data: bytes) -> None:
        self.port.write(data)

    def close(self) -> None:
        self.port.close()


class PipePcm:
    def __init__(self, capture_cmd: list[str], playback_cmd: list[str]):
        self.capture = subprocess.Popen(capture_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.playback = subprocess.Popen(playback_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self, n: int) -> bytes:
        data = self.capture.stdout.read(n)
        return data if data and len(data) == n else b""

    def write(self, data: bytes) -> None:
        try:
            self.playback.stdin.write(data)
            self.playback.stdin.flush()
        except BrokenPipeError:
            pass

    def close(self) -> None:
        for proc in (self.capture, self.playback):
            proc.kill()
            proc.wait()


def alsa_commands(device: str, rate: int) -> tuple[list[str], list[str]]:
    fmt = ["-D", device, "-f", "S16_LE", "-r", str(rate), "-c", "1", "-t", "raw", "-q"]
    return ["arecord", *fmt], ["aplay", *fmt]


def open_link(spec: str, rate: int):
    kind, _, target = spec.partition(":")
    if kind == "serial":
        import serial
        return SerialPcm(serial.Serial(target, baudrate=115200, timeout=0.1))
    if kind == "alsa":
        return PipePcm(*alsa_commands(target, rate))
    raise ValueError(f"unknown audio link {spec!r}, want serial:/dev/... or alsa:hw:...")
