import logging
import os

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from bot import db
from pairing import pairing

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("call-bridge")

DB_PATH = os.environ.get("CALL_BRIDGE_DB", "call-bridge.db")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "call-bridge control bot. /register to set up a bridge, /call <bridge_id> <number> to place a call."
    )


async def cmd_register(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("usage: /register <bridge_id>")
        return
    bridge_id = context.args[0]
