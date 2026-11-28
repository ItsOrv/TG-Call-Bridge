# Architecture

## Reality check first

A Telegram **bot** (Bot API) cannot join a voice call or a voice chat —
confirmed, the Bot API only has `sendVoice`/`sendAudio` (file upload),
no live-stream primitive. Live audio only exists via MTProto (user
accounts), through libraries like tgcalls. So "control" and "audio"
have to be split, and there are two real options for the audio leg —
we should build the first one and keep the second as a fallback, not
pretend there's only one path:

- **Option A — Telegram voice chat + userbot** (original plan).
  Control = the bot. Audio = a Telegram **group voice chat**, joined
  by a userbot session (Pyrogram/Telethon) on both the caller and the
  bridge side, streaming raw PCM via a library — checked and confirmed
  current: `pytgcalls` is alive (maintained, pushed within the last
  month) and does support raw/device audio I/O, not just file
  playback. There's also a newer, actively-promoted alternative,
  **TgCaller**, pitched by the pytgcalls project itself as the
  simpler/faster successor — worth prototyping against before locking
  in a library. Real, unresolved risk: nobody has published real
  round-trip latency numbers for this path used as an actual phone
  call (as opposed to a music/voice-chat bot); we won't know if it's
  usable for a live conversation until we test it ourselves. Also
  carries standing ToS/ban risk for the userbot account, since
  Telegram actively watches for automated behavior in voice chats —
  budget for burner accounts, not a single throwaway.
- **Option B — SIP/VoIP bridge, Telegram for control only.** Bridge
  device runs a standard GSM-to-SIP gateway (`chan_dongle`/
  `chan_mobile` on Asterisk, or FreeSWITCH equivalent) — this is a
  well-established, boring, reliable pattern with known latency
  behavior. Telegram's bot only handles control: who's approved,
  which bridge, what number — and hands the caller a SIP URI/softphone
  config to actually place the call from any SIP client (Linphone,
  Zoiper). Less "magical" (caller needs a SIP app, not just Telegram),
  but no dependency on Telegram's undocumented WebRTC internals and no
  ToS exposure. We looked for existing GSM-to-Telegram bridge projects
  specifically — the ones that exist are dead or proof-of-concept only
  (a 2021 Asterisk-forum project with no activity since, a 2-star
  work-in-progress SIP-to-Telegram bridge on GitHub) — so neither
  option has a mature reference implementation to build on; we're
  near the frontier either way.

**Decision for v1: build Option A first** (it's the more novel/useful
part of this project — call entirely through Telegram, no extra app),
but structure the bridge-agent's audio interface so Option B can be
swapped in later without touching the SIM/modem code.

This needs its own Telegram account (or a small pool of them) for the
userbot side — separate from the bot token. That has to be spelled
out in the README so nobody's surprised later.

## Components

```
caller (Telegram)
   |
   |  /call <bridge_id> <number>
   v
+----------------+        control (bot API, long poll/webhook)
|   bot-server   |<-------------------------------------------+
+----------------+                                             |
   |  approves? checks whitelist for (user, bridge)            |
   |  tells bridge: "dial +98...", tells caller: "join VC X"   |
   v                                                            |
+----------------+        audio (MTProto voice chat)      +-----------+
| shared voice   |<------------------------------------->| bridge-   |
| chat (group)   |                                        | agent     |
+----------------+                                        +-----------+
                                                                 |
                                                          dials/answers
                                                                 v
                                                          SIM / GSM modem
                                                       (Android telephony
                                                        or AT-command modem)
```

## Pieces

### 0. Audio library choice
- Prototype both `pytgcalls` and `TgCaller` early with a trivial
  "loop my mic into a voice chat" test before writing the real
  bridge — pick whichever is actually less painful in practice, and
  measure round-trip latency while we're at it. This is the one part
  of the plan with no existing reference to copy, so it gets a spike,
  not a straight build.
- Library: `py-tgcalls` 3.x on top of `ntgcalls` (the maintained one).
  The PyPI name `pytgcalls` is MarshalX's old binding, last released
  2021 — don't use it.
- Codec: Opus, inside `ntgcalls`' WebRTC stack. Python never sees it.
  We hand it raw PCM with `send_frame(..., Device.MICROPHONE, pcm)` on
  a `MediaStream(ExternalMedia.AUDIO)` and get raw PCM back from
  `stream_frame` updates after `record(RecordStream(audio=True))`.
  Format is s16le mono at the rate set in `AudioParameters` — we use
  48 kHz, 10 ms frames (960 bytes). There is no bitrate knob in 3.0;
  `AudioParameters.bitrate` is actually the sample rate.
- Private calls work, not just group voice chats: `play(user_id)`
  rings the user's Telegram app and waits until they pick up. So the
  caller gets an ordinary Telegram call from the bridge account, no
  group or invite link needed.

### 1. `bot/` — control plane
- Python, `python-telegram-bot` or `aiogram`.
- Commands: `/call <number>`, `/hangup`, `/status`, admin commands to
  manage the whitelist (`/approve <user_id>`, `/revoke <user_id>`,
  `/bridges`).
- Whitelist stored per-bridge: which Telegram user IDs may place
  calls through which bridge. No open access — every caller has to be
  explicitly approved by the bridge owner before `/call` does
  anything.
- On an approved `/call`, queues a `dial` for the bridge (served over
  `bot/api.py`, authenticated with the bridge secret) and tells the
  caller to expect a Telegram call from the bridge account.
- Persists: whitelist, bridge registry (bridge_id ↔ owner ↔ pairing
  secret), call log (who called what, when, duration) — SQLite is
  enough to start.

### 2. `bridge_agent/` — runs on the device with the SIM
Two supported targets:
- **Android (rooted)**: this is the highest-risk part of the whole
  project and earlier drafts of this doc oversold it. Correction:
  `chenxiaolong/BCR` proves the **capture** half only — reading the
  `VOICE_CALL` stream needs the system-only `CAPTURE_AUDIO_OUTPUT`
  permission (system app / Magisk module) plus an `InCallService`
  binding. BCR is a call *recorder*; it never writes audio back into
  the call. There is **no public Android API that injects PCM into an
  active carrier call's uplink**, and root does not create one —
  SELinux and vendor policy still apply. The only documented software
  route is OEM-specific: AOSP's Crosshatch (Pixel 3) Android 10 audio
  policy declares a `Telephony Tx` port and an `incall_music_uplink`
  mix port with `AUDIO_OUTPUT_FLAG_INCALL_MUSIC` routed to it. That is
  evidence to investigate on one specific build, not a portable
  method. So: **do not advertise "supports rooted Android."** Support
  is per *device tuple* — handset model, SoC/modem, baseband, build
  fingerprint, Android release, radio mode, SIM operator — and passing
  on one tuple says nothing about any other.
- **Linux + GSM/USB modem**: talks AT commands (ATD, ATA, AT+CHUP)
  over serial (pyserial) to dial/answer, and pulls audio via the
  modem's audio interface (many USB modems expose a PCM/USB-audio
  path) into ALSA/PulseAudio.
- Both variants run the same userbot audio bridge: audio in from the
  SIM call → encoded → pushed into the shared voice chat; audio from
  the voice chat → decoded → played into the SIM call leg.
- Connects to `bot-server` over the same bot's control channel (or a
  lightweight websocket, TBD) to receive dial instructions and report
  state.

### 3. `pairing/` — whitelist & trust
- A bridge is registered once with a pairing secret (shown to the
  bridge owner at setup time, entered on the device).
- The bridge owner approves specific Telegram user IDs to call
  through their bridge. Nobody else's `/call` does anything, even if
  they know the bot.
- Not optional, implemented in `bot/policy.py`: per-caller rate limit,
  call duration cap, one concurrent call per bridge, emergency-number
  blocklist, and an owner kill switch. Abuse (spam calls, or long
  calls running up someone's SIM bill) is the main risk of handing out
  a phone line, so these are defaults rather than settings.

### 4. Owner-operated, not a volunteer pool
Earlier notes in this project floated a pool of volunteer or hidden
"zombie" devices. That is now explicitly rejected. A device must never
be placed in a home, office or university without the informed consent
of the device owner, the SIM subscriber and whoever is responsible for
the premises. A shared pool also can't assure host consent, SIM
liability, abuse handling or reliability without rebuilding the exact
central authority the design was trying to avoid — and it puts the
person inside Iran at the center of the risk. The unit of deployment
is **one owner, one bridge, explicitly authorized callers**.

### 5. Trust boundary — say this out loud
The bridge decodes Telegram media in order to put it on the cellular
network. **Telegram's end-to-end encryption ends at the bridge.** The
carrier leg is an ordinary phone call: the operator sees subscriber,
destination number, time and duration, and Iran's mobile network
should be assumed to be subject to lawful-intercept capability. The
project must never imply the cellular half is private, and must not
record audio.

## Data flow for one call

As built (private Telegram call, no group voice chat):

1. Caller sends `/call <bridge> <number>`, confirms with the button.
2. Bot checks whitelist, policy and bridge health, logs the call and
   queues `dial` for the bridge.
3. Bridge picks it up on its next `GET /v1/commands` (1 s poll).
4. Bridge rings the caller from its Telegram account (`play(user_id)`),
   waits up to 45 s. Declined or unanswered → `ended/declined`, nothing
   is dialed.
5. Bridge dials on the modem and polls `AT+CLCC`. On `active` it sends
   the audio-on AT command, starts the pump and reports `answered`.
6. Pump: each 20 ms modem chunk is upsampled 8→48 kHz and sent as two
   10 ms frames; Telegram frames are downsampled into a 200 ms jitter
   buffer that is drained in step with the modem.
7. Any of: `/hangup` (bot queues `hangup`), caller hangs up on
   Telegram, far end hangs up (`CLCC` empty), 10 min cap, or losing the
   bot for ~10 s → both legs torn down, `ended/<result>` reported.

## Latency: what we're actually up against

Two lossy, jitter-prone domains sit back to back — Telegram media in
one, the cellular leg in the other. Planning envelope per direction,
to be replaced by measurements, not quoted as fact:

| Contributor | Lab (ms) | Bad day (ms) |
|---|---:|---:|
| Telegram framing/codec | 15 | 65 |
| Internet path + jitter buffer | 20 | 100 |
| Bridge decode/resample/echo | 25 | 100 |
| Android vendor audio route | 20 | 75 |
| Cellular network + modem | 80 | 250 |
| **Total one-way** | **160** | **590** |

~160 ms one way is a usable conversation. 400–590 ms feels laggy,
makes interruption awkward and worsens echo. Target **stability before
minimum delay**: fixed 20 ms media blocks, bounded jitter buffer,
deterministic resampling, conservative AGC, continuous drift
correction. Never fall back to "play through the speaker and re-record
through the mic" — that's echo, room noise and a privacy leak, not a
service path.

## Go/no-go gates

| Gate | Evidence needed | If it fails |
|---|---|---|
| G1 device media route | 30 min full-duplex call on the real SIM, injected + captured PCM, no speaker-mic loop, no global SELinux permissive | stop, or change hardware strategy — don't build a product on an unproven audio path |
| G2 Telegram endpoint | reproducible in/out Telegram calls with consent | stop bridge work until the client is maintainable |
| G3 quality | measured one-way delay, jitter, loss, drift, drop rate on the declared tuple | make no usability claims, don't widen support |
| G4 host safety | dedicated device, no audio retention, kill switch, local-only defaults, carrier-metadata disclosure | no tester distribution |
| G5 legal | jurisdiction-specific review of the deployment and SIM terms | no operational deployment in Iran |

Order matters: prove G1 on real hardware **before** investing in
backend, installer, dashboards or any multi-device work. If G1 can't
be passed, pivot to the SIP/USB-modem architecture (Option B) rather
than normalizing unsupported Android audio interception.

## Open questions to resolve before writing code
- Which single Android device tuple to attempt G1 on (the Crosshatch
  `incall_music_uplink` route is the lead worth chasing first).
- Which GSM modem to target first for the Linux path (matters for AT
  command quirks and audio routing).
- Whether the userbot session lives on the bridge owner's own account
  or a dedicated throwaway account (recommend throwaway, so a call
  history doesn't pollute the owner's real Telegram account).
