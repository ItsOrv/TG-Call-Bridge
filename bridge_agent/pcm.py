import subprocess


class SerialPcm:
    def __init__(self, port, max_empty_reads: int = 5):
        self.port = port
        self.max_empty_reads = max_empty_reads

    def read(self, n: int) -> bytes:
