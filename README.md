# call-bridge

Make a phone call over a real SIM card from a Telegram bot.

## Why

Sometimes you need to place or receive a phone call on a specific SIM
(a specific country, a specific number) but you're not physically near
that SIM. call-bridge turns a phone (or a Linux box with a SIM/GSM
modem) into a "bridge": you trigger a call from a Telegram bot, the
bridge device places it on its SIM, and audio flows between you and
the bridge over Telegram.

Nobody hosts this for you. You run your own bot token and your own
bridge device. It's just glue between Telegram and a SIM.

## How it works

