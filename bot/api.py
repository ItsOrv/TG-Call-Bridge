import logging

from aiohttp import web

from bot import gateways
from core.controller import AuthDenied

log = logging.getLogger("call-bridge.api")

