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
