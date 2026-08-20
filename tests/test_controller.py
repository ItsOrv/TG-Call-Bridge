import pytest

from bot import db, gateways, policy
from core.controller import CallController, CallDenied, CallRequest


def setup_bridge(approved=True, state=gateways.IDLE):
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    db.record_heartbeat(conn, "b1", state)
    if approved:
        db.approve_caller(conn, "b1", 42)
    return conn, CallController(conn)


def req(number="+989121234567"):
    return CallRequest(bridge_id="b1", caller_id=42, number=number)

