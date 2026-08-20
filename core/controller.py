from dataclasses import dataclass

from bot import db, gateways, policy


class CallDenied(Exception):
    pass


@dataclass
class CallRequest:
    bridge_id: str
    caller_id: int
    number: str


@dataclass
class CallHandle:
    call_id: int
    bridge_id: str
    number: str


class CallController:
    """Transport-neutral call rules.

    The Telegram bot is one adapter over this; a Matrix or SIP adapter
    would reuse it unchanged.
    """

    def __init__(self, conn):
        self.conn = conn

    def authorize(self, request: CallRequest) -> str:
