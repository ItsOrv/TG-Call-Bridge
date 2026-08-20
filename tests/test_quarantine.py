from bot import db, gateways


def test_heartbeat_does_not_clear_quarantine():
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    db.set_state(conn, "b1", gateways.QUARANTINED)
    db.record_heartbeat(conn, "b1", gateways.IDLE)
    row = db.get_bridge(conn, "b1")
    assert row[3] == gateways.QUARANTINED
    assert row[4] > 0


def test_unquarantine_resets_bridge():
    conn = db.connect(":memory:")
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    db.set_state(conn, "b1", gateways.QUARANTINED)
    db.bump_failures(conn, "b1")
    db.set_enabled(conn, "b1", False)
    db.unquarantine(conn, "b1")
    row = db.get_bridge(conn, "b1")
    assert row[3] == gateways.IDLE
    assert row[5] == 0
    assert row[6] == 1
