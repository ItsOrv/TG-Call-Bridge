from bot import db, gateways


def test_heartbeat_does_not_clear_quarantine():
    conn = db.connect(":memory:")
