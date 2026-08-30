from bot import db


def make_conn():
    return db.connect(":memory:")


def test_unapproved_caller_is_rejected():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    assert db.is_approved(conn, "b1", 42) is False


