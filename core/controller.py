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
