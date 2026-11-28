# call-bridge

Place a phone call over a real SIM card from a Telegram bot.

> **Status: research prototype. The audio path does not work yet.**
> The control plane (approvals, call policy, gateway health, CDR) is
> built and tested. The part that actually moves voice between Telegram
> and the SIM is unproven — see [Does this work yet?](#does-this-work-yet).

## Why

Sometimes you need to place a call on a specific SIM — a specific
country, a specific number — but you aren't near that SIM. call-bridge
turns a phone (or a Linux box with a GSM modem) into a bridge: you
trigger a call from a Telegram bot, the bridge dials on its SIM, and
audio flows between you and the bridge.

Typical case: someone abroad wants to reach a relative on an ordinary
Iranian mobile number who doesn't use Telegram.

Nobody hosts this for you. You run your own bot token and your own
bridge device.

## How it works

- **bot** — the Telegram-facing control plane. Approvals, call policy,
  gateway health, kill switch. Runs anywhere.
- **bridge_agent** — runs next to the SIM. Dials/answers on command,
  keeps the SIM in a known state, reports health.
- **core** — transport-neutral call rules, so Telegram is one adapter
  rather than something welded through the whole codebase.
- **pairing** — per-bridge pairing secrets.

## Access control

A bridge only accepts calls from users its owner explicitly approved.
There is no open "anyone can call" mode, on purpose: an unapproved bot
is an open relay for spam calls, and that gets the SIM blocked or the
owner in trouble. Enforced defaults:

- explicit per-bridge caller allowlist
- per-device pairing secret, rotatable and revocable — no shared password
- one call at a time per bridge
- 6 calls/hour per caller
- 10 minute maximum call length
- emergency numbers blocked
- owner kill switch (`/kill`) that cuts live calls and disables the bridge
- three consecutive failures quarantines a bridge
- no audio is ever recorded

## Important: don't use the same SIM for internet and the bridge

If the bridge device's internet comes from the **same** SIM it makes
calls on, an incoming or outgoing call can drop that SIM's data
session — killing the very connection call-bridge needs to talk to
Telegram. Put the bridge on Wi-Fi/Ethernet, or use a second data SIM,
and keep the call SIM dedicated to calls.

## What you should know before running this

**Telegram's encryption ends at the bridge.** Audio has to be decoded
to put it on the cellular network. The carrier leg is an ordinary
phone call: your operator sees the destination number, the time and
the duration. Do not treat the cellular half as private, and do not
tell anyone else it is.

**Use a dedicated device.** Not your personal phone, not your personal
Telegram account.

**Legality is unresolved and depends on where you are.** Converting
foreign-originated internet calls into local cellular calls may count
as operating a regulated telecom service in your jurisdiction, and
SIM contracts often forbid gateway use. Nobody on this project can
tell you it's safe. If you're placing the device in Iran, understand
that the person hosting it — not the repository — carries the risk.
Get local legal advice before doing anything beyond a personal test.

**Never place a device somewhere without consent.** The device owner,
the SIM subscriber and whoever is responsible for the premises must
all knowingly agree. No hidden devices.

## Does this work yet?

| Piece | State |
|---|---|
| Caller approval / whitelist | working, tested |
| Device enrollment, rotation, revocation | working, tested |
| Call policy (rate, duration, concurrency, emergency block) | working, tested |
| Gateway health, quarantine, kill switch | working, tested |
| Call records | working, tested |
| Agent reconnect + hangup on link loss | working, tested |
| GSM modem AT commands | written, **never tested against real hardware** |
| Telegram audio leg | **not built** |
| Android bridge | **not built** |

The hard, unsolved problem is injecting audio into an active cellular
call's uplink. There is no public Android API for it and root does not
create one; the only documented route is OEM-specific. Support will be
per exact device model + build, never a blanket "works on rooted
Android". See `docs/architecture.md`.

## Running the tests

```
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

## Docs

- `docs/architecture.md` — design, the two audio options, latency budget, go/no-go gates
- `docs/plan.md` — phase plan

## License

MIT
