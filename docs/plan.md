# Plan

Open-source, self-hosted, no revenue. Real commits as we go, small
and real — no giant drops.

## Phase 0 — repo skeleton (this step)
- README, architecture doc, this plan, LICENSE, .gitignore.
- Empty `bot/`, `bridge_agent/`, `pairing/` dirs with a stub entry
  point each so the layout is real from commit one.

## Phase 1 — control plane only (no audio yet)
- `bot/`: Telegram bot that can register a bridge, approve/revoke
  callers, and accept `/call` — but it only *logs* what it would do.
  Get the whitelist and pairing logic solid and tested before touching
  audio or a modem.
- SQLite schema: bridges, whitelist entries, call log.
- Unit tests for the whitelist logic (this is the part that matters
  most for safety — get it right first).

## Phase 2 — bridge-agent, Linux + GSM modem path
- Pick one cheap/common USB GSM modem to target first.
- AT-command dial/answer/hangup over serial.
- Wire it to the control plane: bridge registers itself, receives
  dial instructions, reports call state back.
- No Telegram audio yet — just prove the modem leg works
  (dial out, detect answer, detect hangup) end to end.

## Phase 3 — audio spike, then the real bridge (the hard part)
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

## Phase 4 — Android bridge-agent
- Same control/audio contract as the Linux agent, implemented for a
  rooted Android phone. Follow `chenxiaolong/BCR`'s approach (Magisk
  module, `CAPTURE_AUDIO_OUTPUT` system permission, `InCallService`
  for call state) rather than reinventing the audio-access method.
- This is a second implementation of the same interface, not a
  rewrite of Phase 2/3.

## Phase 5 — hardening for open-source release
- Clear setup docs for both bridge types.
- The internet-vs-SIM warning from the README front and center in
  bridge setup docs, not buried.
- Abuse guards: per-caller rate limit, max call duration, ability for
  a bridge owner to revoke access instantly.
- Legal/README note: this moves real phone traffic across a border;
  local telecom law is the operator's responsibility, not something
  this project can vet for you.
- Userbot accounts get flagged/banned by Telegram over time (standing
  risk, not one-time) — document rotating burner accounts as routine
  maintenance, not an edge case.

## Not doing (for now)
- No hosted service — everyone runs their own bot + bridge.
- No payments/billing.
- No support for unrooted Android (no reliable call-audio access
  without root, per the earlier discussion in this topic).
