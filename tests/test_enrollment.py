import pytest

from bot import db, gateways
from core.controller import AuthDenied, CallController
from pairing import pairing


def setup(secret="s3cret"):
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash=pairing.hash_secret(secret))
    return conn, CallController(conn)


def test_heartbeat_needs_the_right_secret():
    conn, controller = setup()
