import numpy as np

from bridge_agent.audio import AudioBridge, JitterBuffer, frame_bytes, resample


def tone(freq, rate, ms, amp=8000):
    t = np.arange(rate * ms // 1000) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype("<i2").tobytes()


def dominant_freq(pcm, rate):
