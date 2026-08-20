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

