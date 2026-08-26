import logging
import os

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from bot import db
from pairing import pairing

