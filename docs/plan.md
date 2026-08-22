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
