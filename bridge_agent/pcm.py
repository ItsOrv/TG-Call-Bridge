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
