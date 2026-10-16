import asyncio
import logging
import os
import time
from urllib.parse import urlparse

from bridge_agent.agent import NotAnswered
from bridge_agent.audio import AudioBridge
from bridge_agent.control import Unauthorized

log = logging.getLogger("bridge-agent")


class Runner:
    def __init__(self, agent, control, voice, open_audio, audio_on=(), audio_off=(),
                 poll_interval=1.0, heartbeat_interval=30.0, monitor_interval=0.5,
                 ring_timeout=45, answer_timeout=60, link_timeout=20.0, modem_rate=8000):
        self.agent = agent
        self.control = control
        self.voice = voice
        self.open_audio = open_audio
        self.audio_on = list(audio_on)
        self.audio_off = list(audio_off)
        self.poll_interval = poll_interval
        self.heartbeat_interval = heartbeat_interval
        self.monitor_interval = monitor_interval
        self.ring_timeout = ring_timeout
        self.answer_timeout = answer_timeout
        self.link_timeout = link_timeout
        self.modem_rate = modem_rate
        self.call = None
        self.call_task = None
        self.bridge = None
        self.pump = None
        self.stop_reason = None
        self.stopped = asyncio.Event()
        voice.on_hangup = self._remote_hangup

    async def run(self) -> None:
        await self._connect()
        last_ok = last_beat = time.monotonic()
        while not self.stopped.is_set():
            try:
                commands = await asyncio.to_thread(self.control.poll)
                last_ok = time.monotonic()
            except Unauthorized:
                log.error("credential rejected, this bridge was unpaired or rotated — stopping")
                await self._cut("failed")
                self.stopped.set()
                break
            except Exception as exc:
                log.warning("poll failed: %s", exc)
                if time.monotonic() - last_ok >= self.link_timeout:
                    await self._cut("failed")
                    self.agent.on_connection_lost()
                    await self._connect()
                    last_ok = time.monotonic()
                await asyncio.sleep(self.poll_interval)
                continue
            for command in commands:
                await self._handle(command)
            if time.monotonic() - last_beat >= self.heartbeat_interval:
                last_beat = time.monotonic()
                try:
                    await asyncio.to_thread(
                        self.control.heartbeat, self.agent.bridge_id, self.agent.secret, self.agent.state
                    )
                except Exception as exc:
                    log.warning("heartbeat failed: %s", exc)
            await asyncio.sleep(self.poll_interval)

    async def _connect(self) -> None:
        while not await asyncio.to_thread(self.agent.connect):
            await asyncio.sleep(self.agent.next_backoff())

    async def _handle(self, command: dict) -> None:
        if command["type"] == "hangup":
            self.stop_reason = self.stop_reason or "completed"
        elif command["type"] == "dial":
            if self.call is not None:
                await self._report(command["call_id"], "ended", "busy")
                return
            self.call = command
            self.stop_reason = None
            self.call_task = asyncio.create_task(self._place(command))

    async def _remote_hangup(self) -> None:
        self.stop_reason = self.stop_reason or "completed"

    async def _cut(self, reason: str) -> None:
        if self.call_task is not None and not self.call_task.done():
            self.stop_reason = self.stop_reason or reason
            await self.call_task

    async def _place(self, call: dict) -> None:
        result = "failed"
        dialed = False
        self.bridge = self.pump = None
        try:
            try:
                await self.voice.ring(call["caller_id"], self.ring_timeout)
            except NotAnswered:
                result = "declined"
                return
            if self.stop_reason:
                result = "completed"
                return
            dialed = True
            if not await asyncio.to_thread(self.agent.dial, call["number"]):
                return
            result = await self._monitor(call)
        except Exception as exc:
            log.exception("call #%s broke: %s", call["call_id"], exc)
            result = "failed"
        finally:
            if dialed:
                for cmd in self.audio_off:
                    await asyncio.to_thread(self._at, cmd)
                await asyncio.to_thread(self.agent.hangup)
            await self.voice.hangup()
            self.voice.on_audio = None
            await self._stop_audio()
            self.call = None
            await self._report(call["call_id"], "ended", result)

    async def _stop_audio(self) -> None:
        bridge, pump, self.bridge, self.pump = self.bridge, self.pump, None, None
        if bridge is None:
            return
        bridge.stop()
        try:
            await pump
        except Exception as exc:
            log.warning("audio pump died: %s", exc)
        try:
            bridge.link.close()
        except Exception as exc:
            log.warning("closing audio link failed: %s", exc)
        loop = asyncio.get_running_loop()
        answered = False
        bridge = pump = None
        started = time.monotonic()
        while True:
            if self.stop_reason == "failed":
                return "failed", bridge, pump
            if self.stop_reason:
                return ("completed" if answered else "no_answer"), bridge, pump
            if self.agent.call_expired():
                return "timeout", bridge, pump
            state = await asyncio.to_thread(self.agent.modem.call_state)
            if state is None:
                return ("completed" if answered else "no_answer"), bridge, pump
            if state == "active" and not answered:
                answered = True
                for cmd in self.audio_on:
                    await asyncio.to_thread(self._at, cmd)
                bridge = AudioBridge(
                    self.open_audio(),
                    lambda f: asyncio.run_coroutine_threadsafe(self.voice.send(f), loop),
                    modem_rate=self.modem_rate,
                )
                self.voice.on_audio = bridge.from_telegram
                pump = asyncio.create_task(asyncio.to_thread(bridge.run))
                await self._report(call["call_id"], "answered")
            if not answered and time.monotonic() - started > self.answer_timeout:
                return "no_answer", bridge, pump
            await asyncio.sleep(self.monitor_interval)

    def _at(self, command: str) -> None:
        try:
            self.agent.modem.command(command)
        except Exception as exc:
            log.warning("%s failed: %s", command, exc)

    async def _report(self, call_id: int, event: str, result: str = "completed") -> None:
        try:
            await asyncio.to_thread(self.control.event, call_id, event, result)
        except Exception as exc:
            log.warning("couldn't report %s for call #%s: %s", event, call_id, exc)


def parse_proxy(url: str | None) -> dict:
    if not url:
        return {}
    u = urlparse(url)
    if u.scheme in ("socks5", "socks4", "http"):
        proxy = {"proxy_type": u.scheme, "addr": u.hostname, "port": u.port, "rdns": True}
        if u.username:
            proxy.update(username=u.username, password=u.password)
        return {"proxy": proxy}
    if u.scheme == "mtproto":
        from telethon import connection
        return {
            "connection": connection.ConnectionTcpMTProxyRandomizedIntermediate,
            "proxy": (u.hostname, u.port, u.username),
        }
    raise ValueError(f"unsupported proxy {url!r}, want socks5://host:port or mtproto://secret@host:port")


def _split(value: str) -> list[str]:
    return [c.strip() for c in value.split(";") if c.strip()]


def main() -> None:
    import serial
    from telethon import TelegramClient

    from bot import policy
    from bridge_agent.agent import BridgeAgent
    from bridge_agent.control import HttpControl
    from bridge_agent.modem import Modem
    from bridge_agent.pcm import open_link
    from bridge_agent.voice import TelegramVoice

    logging.basicConfig(level=logging.INFO)
    env = os.environ
    bridge_id, secret = env["CALL_BRIDGE_ID"], env["CALL_BRIDGE_SECRET"]
    rate = int(env.get("CALL_BRIDGE_AUDIO_RATE", "8000"))
    audio_spec = env.get("CALL_BRIDGE_AUDIO", "serial:/dev/ttyUSB4")

    modem = Modem(serial.Serial(env.get("CALL_BRIDGE_MODEM", "/dev/ttyUSB2"), 115200, timeout=1))
    control = HttpControl(env["CALL_BRIDGE_URL"], bridge_id, secret)
    agent = BridgeAgent(bridge_id, secret, modem, control, max_call_seconds=policy.MAX_CALL_SECONDS)

    async def go():
        client = TelegramClient(
            env.get("TG_SESSION", "bridge"), int(env["TG_API_ID"]), env["TG_API_HASH"],
            **parse_proxy(env.get("TG_PROXY")),
        )
        voice = TelegramVoice(client)
        runner = Runner(
            agent, control, voice, lambda: open_link(audio_spec, rate),
            audio_on=_split(env.get("CALL_BRIDGE_AUDIO_ON", "AT+CPCMREG=1")),
            audio_off=_split(env.get("CALL_BRIDGE_AUDIO_OFF", "AT+CPCMREG=0")),
            modem_rate=rate,
        )
        await voice.start()
        await runner.run()

    asyncio.run(go())


if __name__ == "__main__":
    main()
