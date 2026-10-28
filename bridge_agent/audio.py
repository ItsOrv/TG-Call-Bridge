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
