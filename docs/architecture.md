# Architecture

## Reality check first

A Telegram **bot** (Bot API) cannot join a voice call or a voice chat —
confirmed, the Bot API only has `sendVoice`/`sendAudio` (file upload),
no live-stream primitive. Live audio only exists via MTProto (user
accounts), through libraries like tgcalls. So "control" and "audio"
have to be split, and there are two real options for the audio leg —
