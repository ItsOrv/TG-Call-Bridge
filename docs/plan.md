# Plan

Open-source, self-hosted, no revenue. Real commits as we go, small
and real — no giant drops.

## Phase 0 — repo skeleton — **done**
- README, architecture doc, this plan, LICENSE, .gitignore.

## Phase 1 — control plane — **done**
- Bot: register a bridge, approve/revoke callers, confirm-before-dial,
  `/bridges` health view, `/hangup`, `/kill`, `/resume`.
- Call policy: number normalization, emergency blocklist, 6 calls/hour,
  10 min cap, one call at a time.
- Gateway health state machine with heartbeat timeout and quarantine
  after 3 consecutive failures.
- Transport-neutral `CallController` so Telegram is one adapter.
- Device enrollment: per-bridge secret, authenticated heartbeat,
  `/rotate` and `/unpair` so a lost device is cut off centrally.
- SQLite: bridges + state, whitelist, per-stage call records.
- `tools/smoke.py` runs the whole flow end to end and prints a report.

## Phase 2 — bridge-agent, Linux + GSM modem path — **partly done**
- AT-command dial/answer/hangup over serial: written and unit-tested
  against a fake port. **Never run against a real modem yet.**
- Agent state machine: reconnect backoff, call duration cap, hangup on
  link loss so the SIM is never left in an uncontrolled call.
- Still open: pick one cheap/common USB GSM modem, buy it, and prove
  the modem leg on real hardware (dial out, detect answer, detect
  hangup, detect NO CARRIER / busy).

## Phase 3 — audio spike, then the real bridge (the hard part) — **built, not tried live**
- Done: bot ↔ bridge HTTP API, call state from `AT+CLCC`, audio pump
  with resampling and jitter buffer, SIMCom/ALSA audio links, Telegram
  leg on `py-tgcalls` 3 as a private call to the caller, agent runner.
  `tools/e2e_call.py` runs a full call against an emulated modem with
  tones both ways.
- Left: one real call. Needs a bot token, a burner Telegram account for
  the bridge, and a real modem — then measure latency (G1).
- Spike first: trivial "loop mic into a voice chat" test with both
  `pytgcalls` and `TgCaller`, measure round-trip latency, pick one.
  Neither library has a track record for this specific use case
  (live two-way phone audio, not music/one-way playback) — verify
  before betting the rest of the project on it.
- If latency turns out too high to hold a real conversation: fall
  back to Option B from `architecture.md` (SIP/VoIP bridge via
  `chan_dongle`/Asterisk, Telegram for control only) instead of
  forcing the voice-chat approach to work.
- Userbot session joins a Telegram voice chat, pipes modem audio
  in/out of it.
- Get one full call working manually: caller in the voice chat hears
  the far end ring and pick up, both sides hear each other.

## Phase 4 — Android bridge-agent (gated on G1)
- Capture half has a reference: BCR (Magisk system app,
  `CAPTURE_AUDIO_OUTPUT`, `InCallService`). The **injection half has
  none** — no public API writes PCM into a live carrier uplink.
- So Phase 4 starts as an experiment on **one device tuple**, chasing
  the OEM `incall_music_uplink` route, not as a build task. If it
  can't be made to work and be documented, don't ship an Android
  bridge at all — say so and stay on the modem path.

## Phase 5 — hardening for open-source release
- Clear setup docs for both bridge types.
- The internet-vs-SIM warning from the README front and center in
  bridge setup docs, not buried.
- Abuse guards — done in `bot/policy.py`, keep them as defaults.
- Legal/README note: this moves real phone traffic across a border;
  local telecom law is the operator's responsibility, not something
  this project can vet for you.
- Userbot accounts get flagged/banned by Telegram over time (standing
  risk, not one-time) — document rotating burner accounts as routine
  maintenance, not an edge case.
- Publish a device support table keyed on build fingerprint, with the
  test evidence behind each row. Never a blanket "supports rooted
  Android".

## Kill criteria — when to stop

Stop the gateway track and fall back to a plain self-hosted
Telegram/Matrix-to-SIP client if, after honest attempts:

- two-way audio can't be made reliable on at least two device/OS
  combinations, or only works via undocumented per-device hacks
- the only stable path can't touch carrier audio at all
- fully loaded cost per connected minute isn't clearly below the
  ~15–17¢/min that Rebtel/KeepCalling/BOSS Revolution already charge
  for calls to Iran — a physical SIM adds cost and risk, so matching
  their price is not a product
- no defensible legal position can be found for the in-country device
- callers can't be authenticated, rate-limited and investigated
  without retaining more than we should
- device-specific regressions eat most of the engineering time

If it dies, keep the control plane, `CallController`, policy engine
and test harness — they're the reusable part.

## Not doing (for now)
- No hosted service — everyone runs their own bot + bridge.
- No multi-gateway pool scheduler with leases. It only pays off with
  several bridges under one control plane; with one owner and an
  unproven audio path it would be scheduling calls that can't carry
  voice yet. Revisit after G1.
- No payments/billing. Charging for calls turns this into a telecom
  service with an operator, an invoice trail and a licensing question;
  the legal position isn't there yet. Revisit only after G5.
- No volunteer/"zombie" device pool — owner-operated only.
- No token, no marketplace, no eSIM automation, no Signal/WhatsApp
  adapters until a single call works end to end.
- No support for unrooted Android (no reliable call-audio access
  without root, per the earlier discussion in this topic).
