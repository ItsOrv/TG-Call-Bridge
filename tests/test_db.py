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


def test_approval_is_per_bridge():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    db.register_bridge(conn, "b2", owner_id=1, secret_hash="y")
    db.approve_caller(conn, "b1", 42)
    assert db.is_approved(conn, "b1", 42) is True
    assert db.is_approved(conn, "b2", 42) is False


def test_call_log_start_and_end():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    call_id = db.log_call_requested(conn, "b1", caller_id=42, number="+98123")
    row = conn.execute("SELECT ended_at FROM calls WHERE id = ?", (call_id,)).fetchone()
    assert row[0] is None
    db.log_call_end(conn, call_id)
    row = conn.execute(
        "SELECT ended_at, result FROM calls WHERE id = ?", (call_id,)
    ).fetchone()
    assert row[0] is not None
    assert row[1] == "completed"


def test_cdr_records_each_stage():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    call_id = db.log_call_requested(conn, "b1", caller_id=42, number="+98123")
    db.log_call_dialing(conn, call_id)
    db.log_call_answered(conn, call_id)
    db.log_call_end(conn, call_id, "completed")
    row = conn.execute(
        "SELECT requested_at, started_at, answered_at, ended_at FROM calls WHERE id = ?",
        (call_id,),
    ).fetchone()
    assert all(value is not None for value in row)


def test_active_and_recent_call_counts():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    call_id = db.log_call_requested(conn, "b1", caller_id=42, number="+98123")
    assert db.active_call_count(conn, "b1") == 1
    assert db.recent_call_count(conn, "b1", 42) == 1
    db.log_call_end(conn, call_id)
    assert db.active_call_count(conn, "b1") == 0
    assert db.recent_call_count(conn, "b1", 42) == 1


def test_heartbeat_and_failure_counters():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    row = db.get_bridge(conn, "b1")
    assert row[3] == "offline"
    db.record_heartbeat(conn, "b1", "idle")
    row = db.get_bridge(conn, "b1")
    assert row[3] == "idle"
    assert row[4] > 0
    assert db.bump_failures(conn, "b1") == 1
    assert db.bump_failures(conn, "b1") == 2
    db.clear_failures(conn, "b1")
    assert db.get_bridge(conn, "b1")[5] == 0


def test_disable_bridge():
    conn = make_conn()
    db.register_bridge(conn, "b1", owner_id=1, secret_hash="x")
    assert db.get_bridge(conn, "b1")[6] == 1
    db.set_enabled(conn, "b1", False)
    assert db.get_bridge(conn, "b1")[6] == 0
