# Running a bridge

Read the risk section of the README first. If you skipped it, go back.

## Don't run this on your personal phone

Use a device you can afford to dedicate and, if it comes to it, wipe.
Not your daily driver, not your personal Telegram account, not a SIM
registered to someone who hasn't agreed to this.

## The SIM/internet trap

If the bridge gets its internet from the same SIM it dials on, a call
can tear down that SIM's data session and the bridge drops off
Telegram mid-call. Symptoms: the bridge goes `offline` in `/bridges`
exactly when a call starts, calls connect but the control plane never
sees them answer.

Fix: give the bridge Wi-Fi or Ethernet, or a second data SIM. Keep the
call SIM for calls only.

## Setup

You need two machines: a server outside the country for the bot, and
the bridge box next to the SIM.

### Bot (server)

1. Create a bot with @BotFather, keep the token out of git.
2. `pip install -r bot/requirements.txt`
3. `CALL_BRIDGE_BOT_TOKEN=... python -m bot.bot`
   The bot also serves the bridge API on `127.0.0.1:8080`
   (`CALL_BRIDGE_API_HOST` / `CALL_BRIDGE_API_PORT`). Expose it only
   through HTTPS (nginx/Caddy) — the bridge sends its secret on every
   request.
4. Message the bot `/register <bridge_id>`. Save the pairing secret it
   gives you — it is shown once.
5. Nobody can call yet. Approve people one at a time:
   `/approve <bridge_id> <their_telegram_user_id>`

### Bridge (Linux + USB GSM modem)

1. A Telegram **user** account for the bridge — a separate account,
   not yours. Callers get rung from it. Get `api_id`/`api_hash` for it
   at my.telegram.org.
2. `pip install -r bridge_agent/requirements.txt` (needs `ffmpeg`
   installed for `py-tgcalls`).
3. Set the environment and run `python -m bridge_agent.runner`. The
   first run asks for the account's login code and saves a session file.

| Variable | Example | |
|---|---|---|
| `CALL_BRIDGE_URL` | `https://bot.example.com` | where the bot's API is |
| `CALL_BRIDGE_ID` / `CALL_BRIDGE_SECRET` | | from `/register` |
| `CALL_BRIDGE_MODEM` | `/dev/ttyUSB2` | AT command port |
| `CALL_BRIDGE_AUDIO` | `serial:/dev/ttyUSB4` or `alsa:hw:1,0` | modem audio |
| `CALL_BRIDGE_AUDIO_RATE` | `8000` | modem PCM rate |
| `CALL_BRIDGE_AUDIO_ON` / `_OFF` | `AT+CPCMREG=1` / `AT+CPCMREG=0` | sent when the call is answered / ends, `;`-separated |
| `TG_API_ID` / `TG_API_HASH` | | bridge account |
| `TG_SESSION` | `bridge` | session file name |
| `TG_PROXY` | `socks5://127.0.0.1:1080` or `mtproto://SECRET@host:443` | if Telegram is filtered |

Defaults are for SIMCom SIM7600 (PCM on its own USB serial port after
`AT+CPCMREG=1`). For a Quectel EC25 use `alsa:` with its USB audio card
and `AT+QPCMV=1,2` / `AT+QPCMV=0`.

**`TG_PROXY` only covers Telegram's control connection.** Call media
goes straight to Telegram's call servers over UDP and does not go
through it. Where Telegram is filtered, the bridge box needs a
system-wide VPN, not just a proxy.

### How a call goes

`/call` → you confirm → the bridge account rings you on Telegram →
you pick up → the bridge dials the number → when the other side
answers, audio starts and you get a message → either side hanging up
ends both legs. If you don't pick up the Telegram call, nothing is
dialed.

## Day to day

- `/bridges` — state and how long since the last heartbeat.
- `/hangup <bridge_id>` — end the call in progress.
- `/kill <bridge_id>` — cut live calls and disable the bridge. Use this
  the moment something looks wrong; it's cheap to undo.
- `/resume <bridge_id>` — re-enable after a kill, or after the bridge
  quarantined itself following 3 consecutive failures.
- `/revoke <bridge_id> <user_id>` — remove a caller immediately.
- `/rotate <bridge_id>` — new pairing secret; the old one stops working at once.
- `/unpair <bridge_id>` — the device can never reconnect. `/resume` does
  **not** undo it; only `/rotate` issues a working credential again.

## States you'll see

| State | Meaning |
|---|---|
| `offline` | no heartbeat for 90s — device down, or lost its network |
| `idle` | ready |
| `dialing` | dialing out |
| `in_call` | call up |
| `failed` | last call failed; recovers to idle |
| `quarantined` | 3 failures in a row, or you killed it — needs `/resume` |

A heartbeat does **not** clear a quarantine. That's deliberate: a
flapping bridge shouldn't quietly put itself back in rotation.

## Limits, and why they're not configurable yet

One call at a time, 6 calls/hour per caller, 10 minutes per call,
emergency numbers blocked, no audio recorded. These protect the SIM
owner more than the caller. If you loosen them, you're the one whose
SIM gets blocked and whose name is on the account.

## If you're asked to hand over the device

That's a real scenario for a device inside Iran, and it's why the
project stores no audio and keeps records minimal. What exists on the
device: which Telegram user IDs are approved, which numbers were
dialed, and when. Assume the carrier independently has the call
metadata regardless of what you keep.

The moment the device leaves your control, run `/unpair <bridge_id>`.
The secret on it stops authenticating, so whoever holds it can't report
state or take calls through your bot.
