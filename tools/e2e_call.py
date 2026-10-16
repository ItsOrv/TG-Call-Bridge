import asyncio
import json
import os
import sys
import tempfile
import threading
import time

import numpy as np
import serial
from aiohttp import web

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import api, db, gateways
from bridge_agent.agent import BridgeAgent
from bridge_agent.control import HttpControl
from bridge_agent.modem import Modem
from bridge_agent.pcm import PipePcm
from bridge_agent.runner import Runner
from core.controller import CallController, CallRequest
from pairing import pairing

SIM_TONE = 1000
CALLER_TONE = 440


class EmulatedModem(threading.Thread):
    def __init__(self, ring_polls=3, active_polls=60):
        super().__init__(daemon=True)
        self.master, slave = os.openpty()
        self.path = os.ttyname(slave)
        self.ring_polls = ring_polls
        self.active_polls = active_polls
        self.in_call = False
        self.log = []

    def run(self):
        buf = b""
        while True:
            try:
                buf += os.read(self.master, 256)
            except OSError:
                return
            while b"\r" in buf:
                line, buf = buf.split(b"\r", 1)
                cmd = line.decode().strip()
                if cmd:
                    self.log.append(cmd)
                    os.write(self.master, self.reply(cmd))

    def reply(self, cmd):
        if cmd.startswith("ATD"):
            self.in_call = True
        elif cmd == "AT+CHUP":
            self.in_call = False
        elif cmd == "AT+CLCC" and self.in_call:
            if self.ring_polls > 0:
                self.ring_polls -= 1
                stat = 3
            elif self.active_polls > 0:
                self.active_polls -= 1
                stat = 0
            else:
                self.in_call = False
                return b"\r\nNO CARRIER\r\n\r\nOK\r\n"
            return f'\r\n+CLCC: 1,0,{stat},0,0,"+989121234567",145\r\n\r\nOK\r\n'.encode()
        return b"\r\nOK\r\n"


class LoopbackVoice:
    def __init__(self):
        self.on_audio = None
        self.on_hangup = None
        self.peer = None
        self.received = bytearray()
        self.rang = []

    async def ring(self, user_id, timeout):
        self.rang.append(user_id)
        self.peer = user_id

    async def send(self, frame):
        self.received += frame
        if self.on_audio:
            t = (np.arange(480) + len(self.received) // 2) / 48000
            self.on_audio((8000 * np.sin(2 * np.pi * CALLER_TONE * t)).astype("<i2").tobytes())

    async def hangup(self):
        self.peer = None


def dominant(pcm, rate):
    x = np.frombuffer(bytes(pcm), dtype="<i2").astype(float)
    if len(x) < rate // 10:
        return None
    return float(np.fft.rfftfreq(len(x), 1 / rate)[np.abs(np.fft.rfft(x)).argmax()])


async def run_server(box, ready):
    conn = db.connect(":memory:")
    secret = pairing.generate_secret()
    db.register_bridge(conn, "demo", 1, pairing.hash_secret(secret))
    db.approve_caller(conn, "demo", 42)
    ctl = CallController(conn)
    runner = web.AppRunner(api.build(ctl))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    box.update(conn=conn, ctl=ctl, secret=secret, runner=runner,
               url=f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}")
    ready.set()


def main():
    tmp = tempfile.mkdtemp()
    played = os.path.join(tmp, "to_sim.raw")
    capture = [sys.executable, "-c",
               "import sys,time,math,struct\n"
               "for n in range(400):\n"
               f" sys.stdout.buffer.write(b''.join(struct.pack('<h', int(8000*math.sin(2*math.pi*{SIM_TONE}*(n*160+i)/8000))) for i in range(160)))\n"
               " sys.stdout.buffer.flush(); time.sleep(0.02)\n"]
    playback = [sys.executable, "-c", f"import sys,shutil; shutil.copyfileobj(sys.stdin.buffer, open({played!r},'wb'), 320)"]

    server_loop = asyncio.new_event_loop()
    box, ready = {}, threading.Event()
    threading.Thread(target=lambda: (asyncio.set_event_loop(server_loop),
                                     server_loop.run_until_complete(run_server(box, ready)),
                                     server_loop.run_forever()), daemon=True).start()
    ready.wait(5)

    def on_server(fn):
        async def wrap():
            return fn()
        return asyncio.run_coroutine_threadsafe(wrap(), server_loop).result(5)

    emu = EmulatedModem()
    emu.start()
    modem = Modem(serial.Serial(emu.path, 115200, timeout=0.2), timeout=2)
    control = HttpControl(box["url"], "demo", box["secret"])
    agent = BridgeAgent("demo", box["secret"], modem, control)
    voice = LoopbackVoice()
    links = []

    def open_audio():
        links.append(PipePcm(capture, playback))
        return links[-1]

    runner = Runner(agent, control, voice, open_audio, audio_on=["AT+CPCMREG=1"],
                    audio_off=["AT+CPCMREG=0"], poll_interval=0.05, monitor_interval=0.05,
                    heartbeat_interval=0.2)
    report = {"steps": []}

    def step(name, ok, detail):
        report["steps"].append({"step": name, "ok": bool(ok), "detail": detail})

    async def scenario():
        task = asyncio.create_task(runner.run())
        await asyncio.sleep(0.3)
        step("bridge comes online over http", on_server(lambda: db.get_bridge(box["conn"], "demo")[3]) == gateways.IDLE,
             on_server(lambda: db.get_bridge(box["conn"], "demo")[3]))
        handle = on_server(lambda: box["ctl"].start_call(CallRequest("demo", 42, "+98 912 123 4567")))
        t0 = time.monotonic()
        while time.monotonic() - t0 < 15:
            row = on_server(lambda: db.get_call(box["conn"], handle.call_id))
            if row[5] is not None:
                break
            await asyncio.sleep(0.1)
        runner.stopped.set()
        if runner.call_task:
            await runner.call_task
        await task
        row = on_server(lambda: box["conn"].execute(
            "SELECT answered_at, ended_at, result FROM calls WHERE id = ?", (handle.call_id,)).fetchone())
        step("caller's telegram rang first", voice.rang == [42], f"rang={voice.rang}")
        step("modem got the dial and audio commands",
             "ATD+989121234567;" in emu.log and "AT+CPCMREG=1" in emu.log and "AT+CHUP" in emu.log,
             " | ".join(c for c in emu.log if c != "AT+CLCC"))
        step("answer and end recorded on the bot side", row[0] and row[1] and row[2] == "completed", f"result={row[2]}")
        up = dominant(voice.received, 48000)
        step("sim audio reaches telegram (1 kHz tone, 8k -> 48k)", up and abs(up - SIM_TONE) < 15,
             f"{len(voice.received)} bytes, peak {up} Hz")
        down_bytes = open(played, "rb").read() if os.path.exists(played) else b""
        down = dominant(down_bytes, 8000)
        step("telegram audio reaches the sim (440 Hz tone, 48k -> 8k)", down and abs(down - CALLER_TONE) < 15,
             f"{len(down_bytes)} bytes, peak {down} Hz")
        step("bridge back to idle", agent.state == gateways.IDLE, agent.state)

    asyncio.run(scenario())
    report["passed"] = sum(s["ok"] for s in report["steps"])
    report["total"] = len(report["steps"])
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
