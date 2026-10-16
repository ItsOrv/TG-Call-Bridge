import numpy as np

from bridge_agent.audio import AudioBridge, JitterBuffer, frame_bytes, resample


def tone(freq, rate, ms, amp=8000):
    t = np.arange(rate * ms // 1000) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype("<i2").tobytes()


def dominant_freq(pcm, rate):
    x = np.frombuffer(pcm, dtype="<i2").astype(float)
    spectrum = np.abs(np.fft.rfft(x))
    return np.fft.rfftfreq(len(x), 1 / rate)[spectrum.argmax()]


def test_resample_lengths_match_rates():
    assert len(resample(bytes(320), 8000, 48000)) == 1920
    assert len(resample(bytes(1920), 48000, 8000)) == 320
    assert resample(b"abcd", 8000, 8000) == b"abcd"


def test_tone_survives_up_and_down():
    src = tone(1000, 8000, 200)
    up = resample(src, 8000, 48000)
    assert abs(dominant_freq(up, 48000) - 1000) <= 10
    back = resample(up, 48000, 8000)
    assert abs(dominant_freq(back, 8000) - 1000) <= 10
    a = np.frombuffer(src, dtype="<i2").astype(float)[20:-20]
