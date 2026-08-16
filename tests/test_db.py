from bot import db


def make_conn():
    return db.connect(":memory:")


def test_unapproved_caller_is_rejected():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    assert db.is_approved(conn, "b1", 42) is False


def test_approve_then_revoke():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    db.approve_caller(conn, "b1", 42)
    assert db.is_approved(conn, "b1", 42) is True
    db.revoke_caller(conn, "b1", 42)
    assert db.is_approved(conn, "b1", 42) is False


