from dataclasses import dataclass

from bot import db, gateways, policy


class CallDenied(Exception):
    pass

