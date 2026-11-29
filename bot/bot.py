import logging
import os
import time

from aiohttp import web
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from bot import api, db, gateways, policy
from core.controller import CallController, CallDenied, CallRequest
from pairing import pairing

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("call-bridge")

DB_PATH = os.environ.get("CALL_BRIDGE_DB", "call-bridge.db")
API_HOST = os.environ.get("CALL_BRIDGE_API_HOST", "127.0.0.1")
API_PORT = int(os.environ.get("CALL_BRIDGE_API_PORT", "8080"))

EVENT_TEXT = {
    ("answered", "completed"): "call #{id} to {number} — answered, you're connected",
    ("ended", "completed"): "call #{id} to {number} — ended",
    ("ended", "no_answer"): "call #{id} to {number} — no answer",
    ("ended", "busy"): "call #{id} to {number} — line busy",
    ("ended", "declined"): "call #{id} — you didn't pick up the Telegram call, nothing was dialed",
    ("ended", "timeout"): "call #{id} to {number} — hit the time limit, hung up",
    ("ended", "failed"): "call #{id} to {number} — failed on the bridge",
}

PRIVACY_NOTICE = (
    "Before you call: audio leaves Telegram's encryption at the bridge device and "
    "travels the rest of the way over a normal cellular network. Your carrier sees "
    "the destination number, time and duration. This tool does not record audio."
)


def _fmt_age(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    return f"{seconds // 3600}h ago"


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "call-bridge — place a call over a real SIM from Telegram.\n\n"
        "Bridge owner:\n"
        "/register <bridge_id> — set up a bridge and get its pairing secret\n"
        "/bridges — your bridges and their health\n"
        "/approve <bridge_id> <user_id> — let someone call through it\n"
        "/revoke <bridge_id> <user_id> — take that away\n"
        "/rotate <bridge_id> — issue a new pairing secret, old one stops working\n"
        "/unpair <bridge_id> — the device can never reconnect (lost or seized)\n"
        "/kill <bridge_id> — stop everything now\n"
        "/resume <bridge_id> — bring it back after a kill or quarantine\n\n"
        "Caller:\n"
        "/call <bridge_id> <number> — ask to place a call\n"
        "/hangup <bridge_id> — end the call in progress\n\n"
        + PRIVACY_NOTICE
    )


async def cmd_register(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /register <bridge_id>")
        return
    bridge_id = context.args[0]
    conn = context.bot_data["db"]
    if db.get_bridge(conn, bridge_id) is not None:
        await update.message.reply_text(f"bridge '{bridge_id}' already exists")
        return
    secret = pairing.generate_secret()
    db.register_bridge(conn, bridge_id, update.effective_user.id, pairing.hash_secret(secret))
    await update.message.reply_text(
        f"bridge '{bridge_id}' registered.\n\n"
        f"pairing secret — enter this once on the bridge device, it won't be shown again:\n"
        f"<code>{secret}</code>\n\n"
        f"nobody can call through this bridge until you /approve them.",
        parse_mode="HTML",
    )


async def cmd_bridges(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = context.bot_data["db"]
    rows = db.list_bridges(conn, update.effective_user.id)
    if not rows:
        await update.message.reply_text("you don't have any bridges. /register <bridge_id>")
        return
    now = int(time.time())
    lines = []
    for bridge_id, state, last_heartbeat, enabled in rows:
        effective = gateways.effective_state(state, last_heartbeat, now)
        age = _fmt_age(now - last_heartbeat) if last_heartbeat else "never"
        flag = "" if enabled else " (disabled)"
        lines.append(f"{bridge_id}: {effective}{flag} — heartbeat {age}")
    await update.message.reply_text("\n".join(lines))


def _owns(conn, bridge_id: str, user_id: int) -> bool:
    bridge = db.get_bridge(conn, bridge_id)
    return bridge is not None and bridge[1] == user_id


async def cmd_approve(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text("usage: /approve <bridge_id> <user_id>")
        return
    bridge_id, user_id = context.args[0], int(context.args[1])
    conn = context.bot_data["db"]
    if not _owns(conn, bridge_id, update.effective_user.id):
        await update.message.reply_text("no such bridge, or you don't own it")
        return
    db.approve_caller(conn, bridge_id, user_id)
    await update.message.reply_text(f"{user_id} can now call through '{bridge_id}'")


async def cmd_revoke(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text("usage: /revoke <bridge_id> <user_id>")
        return
    bridge_id, user_id = context.args[0], int(context.args[1])
    conn = context.bot_data["db"]
    if not _owns(conn, bridge_id, update.effective_user.id):
        await update.message.reply_text("no such bridge, or you don't own it")
        return
    db.revoke_caller(conn, bridge_id, user_id)
    await update.message.reply_text(f"{user_id} revoked from '{bridge_id}'")


async def cmd_rotate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /rotate <bridge_id>")
        return
    bridge_id = context.args[0]
    conn = context.bot_data["db"]
    if not _owns(conn, bridge_id, update.effective_user.id):
        await update.message.reply_text("no such bridge, or you don't own it")
        return
    secret = pairing.generate_secret()
    db.rotate_secret(conn, bridge_id, pairing.hash_secret(secret))
    await update.message.reply_text(
        f"new pairing secret for '{bridge_id}' — the old one no longer works, "
        f"enter this on the device:\n<code>{secret}</code>",
        parse_mode="HTML",
    )


async def cmd_unpair(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /unpair <bridge_id>")
        return
    bridge_id = context.args[0]
    conn = context.bot_data["db"]
    if not _owns(conn, bridge_id, update.effective_user.id):
        await update.message.reply_text("no such bridge, or you don't own it")
        return
    stopped = context.bot_data["controller"].kill(bridge_id)
    db.unpair_bridge(conn, bridge_id)
    await update.message.reply_text(
        f"'{bridge_id}' unpaired, {stopped} call(s) cut. That device can't reconnect. "
        f"/rotate {bridge_id} issues a new secret if you get it back."
    )


async def cmd_kill(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /kill <bridge_id>")
        return
    bridge_id = context.args[0]
    conn = context.bot_data["db"]
    if not _owns(conn, bridge_id, update.effective_user.id):
        await update.message.reply_text("no such bridge, or you don't own it")
        return
    stopped = context.bot_data["controller"].kill(bridge_id)
    await update.message.reply_text(
        f"'{bridge_id}' disabled, {stopped} call(s) cut. /resume {bridge_id} to bring it back."
    )


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /resume <bridge_id>")
        return
    bridge_id = context.args[0]
    conn = context.bot_data["db"]
    if not _owns(conn, bridge_id, update.effective_user.id):
        await update.message.reply_text("no such bridge, or you don't own it")
        return
    db.unquarantine(conn, bridge_id)
    await update.message.reply_text(f"'{bridge_id}' re-enabled")


async def cmd_call(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text("usage: /call <bridge_id> <number>")
        return
    bridge_id, raw_number = context.args[0], context.args[1]
    controller = context.bot_data["controller"]
    request = CallRequest(
        bridge_id=bridge_id, caller_id=update.effective_user.id, number=raw_number
    )

    try:
        number = controller.authorize(request)
    except CallDenied as exc:
        await update.message.reply_text(f"can't place that call — {exc}")
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("call now", callback_data=f"dial:{bridge_id}:{number}"),
                InlineKeyboardButton("cancel", callback_data="cancel"),
            ]
        ]
    )
    await update.message.reply_text(
        f"About to dial <b>{number}</b> through '{bridge_id}'.\n"
        f"Max call length {policy.MAX_CALL_SECONDS // 60} min.\n\n{PRIVACY_NOTICE}",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if query.data == "cancel":
        await query.edit_message_text("cancelled, nothing was dialed")
        return

    _, bridge_id, number = query.data.split(":", 2)
    controller = context.bot_data["controller"]
    request = CallRequest(
        bridge_id=bridge_id, caller_id=query.from_user.id, number=number
    )
    try:
        handle = controller.start_call(request)
    except CallDenied as exc:
        await query.edit_message_text(f"can't place that call — {exc}")
        return

    log.info("call #%s: %s -> %s via %s", handle.call_id, query.from_user.id, number, bridge_id)
    await query.edit_message_text(
        f"call #{handle.call_id} — the bridge account will ring you on Telegram now. "
        f"Pick up, then it dials {number}.\n"
        f"/hangup {bridge_id} to stop."
    )


async def cmd_hangup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /hangup <bridge_id>")
        return
    bridge_id = context.args[0]
    conn = context.bot_data["db"]
    caller_id = update.effective_user.id

    if not (_owns(conn, bridge_id, caller_id) or db.is_approved(conn, bridge_id, caller_id)):
        await update.message.reply_text("no such bridge, or you can't use it")
        return

    if not context.bot_data["controller"].hangup(bridge_id):
        await update.message.reply_text("no call in progress")
        return
    await update.message.reply_text("call ended")


def notifier(app: Application):
    async def notify(handle, event, result):
        template = EVENT_TEXT.get((event, result), "call #{id} — " + f"{event} ({result})")
        try:
            await app.bot.send_message(
                handle.caller_id, template.format(id=handle.call_id, number=handle.number)
            )
        except Exception as exc:
            log.warning("couldn't tell %s about call #%s: %s", handle.caller_id, handle.call_id, exc)
    return notify


async def start_api(app: Application) -> None:
    runner = web.AppRunner(api.build(app.bot_data["controller"], notifier(app)))
    await runner.setup()
    await web.TCPSite(runner, API_HOST, API_PORT).start()
    app.bot_data["api_runner"] = runner
    log.info("bridge api listening on %s:%s", API_HOST, API_PORT)


async def stop_api(app: Application) -> None:
    runner = app.bot_data.get("api_runner")
    if runner is not None:
        await runner.cleanup()


def build_app(token: str) -> Application:
    app = (
        Application.builder()
        .token(token)
        .post_init(start_api)
        .post_shutdown(stop_api)
        .build()
    )
    conn = db.connect(DB_PATH)
    app.bot_data["db"] = conn
    app.bot_data["controller"] = CallController(conn)
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("register", cmd_register))
    app.add_handler(CommandHandler("bridges", cmd_bridges))
    app.add_handler(CommandHandler("approve", cmd_approve))
    app.add_handler(CommandHandler("revoke", cmd_revoke))
    app.add_handler(CommandHandler("rotate", cmd_rotate))
    app.add_handler(CommandHandler("unpair", cmd_unpair))
    app.add_handler(CommandHandler("kill", cmd_kill))
    app.add_handler(CommandHandler("resume", cmd_resume))
    app.add_handler(CommandHandler("call", cmd_call))
    app.add_handler(CommandHandler("hangup", cmd_hangup))
    app.add_handler(CallbackQueryHandler(on_button))
    return app


def main() -> None:
    token = os.environ["CALL_BRIDGE_BOT_TOKEN"]
    build_app(token).run_polling()


if __name__ == "__main__":
    main()
