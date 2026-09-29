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
- **bot** — the Telegram-facing side. Takes call requests from an
  approved user, forwards them to a paired bridge, relays audio.
- **pairing/whitelist** — a bridge only accepts commands from users
  explicitly approved for it. There is no open "anyone can call"
  mode by design — an unapproved bot is an open relay for spam calls
  and abuse, and that gets your SIM banned or worse.

## Important: don't use the same SIM for internet and the bridge

If the bridge device's own internet connection comes from the *same*
SIM it's making/receiving calls on, an incoming call can cut that
SIM's data session — which kills the very connection call-bridge
needs to talk to Telegram. Put the bridge on Wi-Fi/Ethernet (or a
second data SIM) and keep the "call" SIM dedicated to calls.

## Status

Early planning. Nothing runs yet — see `docs/plan.md` and
`docs/architecture.md`.

## License

TBD (leaning MIT for the reference implementation).
