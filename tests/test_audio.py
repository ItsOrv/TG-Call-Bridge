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
    b = np.frombuffer(back, dtype="<i2").astype(float)[20:-20]
    assert np.corrcoef(a, b)[0, 1] > 0.95


def test_downsampling_cuts_what_8k_cannot_carry():
    high = tone(7000, 48000, 200)
    low = resample(high, 48000, 8000)
    rms_in = np.sqrt(np.mean(np.frombuffer(high, dtype="<i2").astype(float) ** 2))
    rms_out = np.sqrt(np.mean(np.frombuffer(low, dtype="<i2").astype(float) ** 2))
    assert rms_out < rms_in * 0.25


def test_jitter_buffer_pads_on_underrun_and_drops_oldest():
    jb = JitterBuffer(max_bytes=8)
    jb.push(b"\x01\x00\x02\x00")
    assert jb.pop(8) == b"\x01\x00\x02\x00" + bytes(4)
    assert jb.underruns == 1
    jb.push(bytes(range(12)))
    assert len(jb) == 8
    assert jb.dropped == 4
    assert jb.pop(8) == bytes(range(4, 12))


class FakeLink:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.written = []

    def read(self, n):
        return self.chunks.pop(0) if self.chunks else b""

    def write(self, data):
        self.written.append(data)


def test_pump_sends_two_10ms_frames_per_20ms_chunk_and_writes_back():
    sent = []
    link = FakeLink([tone(440, 8000, 20)] * 3)
    bridge = AudioBridge(link, sent.append)
    bridge.from_telegram(tone(440, 48000, 20))
    while bridge.pump_once():
        pass
    assert len(sent) == 6
    assert all(len(f) == frame_bytes(48000, 10) == 960 for f in sent)
    assert [len(w) for w in link.written] == [320, 320, 320]
    assert any(link.written[0]) and not any(link.written[2])


def test_downlink_latency_is_capped():
    bridge = AudioBridge(FakeLink([]), lambda f: None, max_buffer_ms=200)
    for _ in range(100):
        bridge.from_telegram(tone(440, 48000, 10))
    assert len(bridge.down) <= frame_bytes(8000, 200)


def test_run_survives_a_quiet_link_until_stopped():
    import threading

    link = FakeLink([b""] * 5 + [tone(440, 8000, 20)])
    sent = []
    bridge = AudioBridge(link, sent.append)
    t = threading.Thread(target=bridge.run, kwargs={"idle_wait": 0.001})
    t.start()
    for _ in range(200):
        if sent:
            break
        threading.Event().wait(0.005)
    bridge.stop()
    t.join(2)
    assert len(sent) == 2 and not t.is_alive()
