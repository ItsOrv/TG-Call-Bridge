import pytest

from bot import db, gateways, policy
from core.controller import CallController, CallDenied, CallRequest


def setup_bridge(approved=True, state=gateways.IDLE):
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
