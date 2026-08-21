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
    controller.heartbeat("b1", "s3cret", gateways.IDLE)
    assert db.get_bridge(conn, "b1")[3] == gateways.IDLE


def test_wrong_secret_cannot_move_a_bridge():
    conn, controller = setup()
    with pytest.raises(AuthDenied):
        controller.heartbeat("b1", "guess", gateways.IDLE)
    assert db.get_bridge(conn, "b1")[3] == gateways.OFFLINE


def test_unknown_bridge_is_rejected():
    _, controller = setup()
    with pytest.raises(AuthDenied):
        controller.heartbeat("nope", "s3cret", gateways.IDLE)


def test_rotation_invalidates_the_old_secret():
    conn, controller = setup()
    db.rotate_secret(conn, "b1", pairing.hash_secret("new-one"))
    with pytest.raises(AuthDenied):
        controller.authenticate("b1", "s3cret")
    assert controller.authenticate("b1", "new-one") is not None


def test_unpaired_device_can_never_reconnect():
    conn, controller = setup()
    db.unpair_bridge(conn, "b1")
    with pytest.raises(AuthDenied):
        controller.authenticate("b1", "s3cret")
    assert db.get_bridge(conn, "b1")[6] == 0


def test_resume_does_not_restore_an_unpaired_credential():
    conn, controller = setup()
    db.unpair_bridge(conn, "b1")
    db.unquarantine(conn, "b1")
    with pytest.raises(AuthDenied):
        controller.authenticate("b1", "s3cret")


def test_empty_hash_never_verifies():
    assert pairing.verify_secret("", "") is False
    assert pairing.verify_secret("anything", "") is False
