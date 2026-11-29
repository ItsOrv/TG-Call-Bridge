import threading

import numpy as np

TELEGRAM_RATE = 48000
TELEGRAM_FRAME_MS = 10
SAMPLE_BYTES = 2


def frame_bytes(rate: int, ms: int) -> int:
    return rate * ms // 1000 * SAMPLE_BYTES


def resample(pcm: bytes, src: int, dst: int) -> bytes:
    if src == dst or not pcm:
        return pcm
    x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32)
    if dst < src:
        k = max(1, round(src / dst))
        x = np.convolve(x, np.ones(k, dtype=np.float32) / k, mode="same")
    n_out = round(len(x) * dst / src)
    y = np.interp(np.arange(n_out) * (src / dst), np.arange(len(x)), x)
    return np.clip(np.round(y), -32768, 32767).astype("<i2").tobytes()


class JitterBuffer:
    def __init__(self, max_bytes: int):
        self.max_bytes = max_bytes
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.underruns = 0
        self.dropped = 0

    def push(self, data: bytes) -> None:
        with self.lock:
            self.buf += data
            over = len(self.buf) - self.max_bytes
            if over > 0:
                over += over % SAMPLE_BYTES
                del self.buf[:over]
                self.dropped += over

    def pop(self, n: int) -> bytes:
        with self.lock:
            out = bytes(self.buf[:n])
            del self.buf[:n]
        if len(out) < n:
            self.underruns += 1
            out += bytes(n - len(out))
        return out

    def __len__(self) -> int:
        return len(self.buf)


class AudioBridge:
    def __init__(self, link, send_up, modem_rate: int = 8000, chunk_ms: int = 20,
                 max_buffer_ms: int = 200):
        self.link = link
        self.send_up = send_up
        self.modem_rate = modem_rate
        self.chunk = frame_bytes(modem_rate, chunk_ms)
        self.up_frame = frame_bytes(TELEGRAM_RATE, TELEGRAM_FRAME_MS)
        self.down = JitterBuffer(frame_bytes(modem_rate, max_buffer_ms))
        self.stopped = threading.Event()

    def from_telegram(self, pcm: bytes) -> None:
        self.down.push(resample(pcm, TELEGRAM_RATE, self.modem_rate))

    def pump_once(self) -> bool:
        chunk = self.link.read(self.chunk)
        if not chunk:
            return False
        up = resample(chunk, self.modem_rate, TELEGRAM_RATE)
        for i in range(0, len(up) - self.up_frame + 1, self.up_frame):
            self.send_up(up[i:i + self.up_frame])
        self.link.write(self.down.pop(len(chunk)))
        return True

    def run(self, idle_wait: float = 0.02) -> None:
        while not self.stopped.is_set():
            if not self.pump_once():
                self.stopped.wait(idle_wait)

    def stop(self) -> None:
        self.stopped.set()
