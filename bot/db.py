import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS bridges (
    bridge_id TEXT PRIMARY KEY,
    owner_id INTEGER NOT NULL,
    secret_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'offline',
    last_heartbeat INTEGER NOT NULL DEFAULT 0,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS whitelist (
    bridge_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (bridge_id, user_id)
);

CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bridge_id TEXT NOT NULL,
    caller_id INTEGER NOT NULL,
    number TEXT NOT NULL,
    requested_at INTEGER NOT NULL,
    started_at INTEGER,
    answered_at INTEGER,
    ended_at INTEGER,
    result TEXT
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def register_bridge(conn, bridge_id: str, owner_id: int, secret_hash: str) -> None:
    conn.execute(
        "INSERT INTO bridges (bridge_id, owner_id, secret_hash, created_at) VALUES (?, ?, ?, ?)",
        (bridge_id, owner_id, secret_hash, int(time.time())),
    )
    conn.commit()


def get_bridge(conn, bridge_id: str):
    row = conn.execute(
        "SELECT bridge_id, owner_id, secret_hash, state, last_heartbeat, "
        "consecutive_failures, enabled FROM bridges WHERE bridge_id = ?",
        (bridge_id,),
    ).fetchone()
    return row


def list_bridges(conn, owner_id: int):
    return conn.execute(
        "SELECT bridge_id, state, last_heartbeat, enabled FROM bridges "
        "WHERE owner_id = ? ORDER BY bridge_id",
        (owner_id,),
    ).fetchall()


def record_heartbeat(conn, bridge_id: str, state: str) -> None:
    conn.execute(
        "UPDATE bridges SET state = ?, last_heartbeat = ? "
        "WHERE bridge_id = ? AND state != 'quarantined'",
        (state, int(time.time()), bridge_id),
    )
    conn.execute(
        "UPDATE bridges SET last_heartbeat = ? WHERE bridge_id = ? AND state = 'quarantined'",
        (int(time.time()), bridge_id),
    )
    conn.commit()


def unquarantine(conn, bridge_id: str) -> None:
    conn.execute(
        "UPDATE bridges SET state = 'idle', consecutive_failures = 0, enabled = 1 "
        "WHERE bridge_id = ?",
        (bridge_id,),
    )
    conn.commit()


def rotate_secret(conn, bridge_id: str, secret_hash: str) -> None:
    conn.execute(
        "UPDATE bridges SET secret_hash = ? WHERE bridge_id = ?",
        (secret_hash, bridge_id),
    )
    conn.commit()


def unpair_bridge(conn, bridge_id: str) -> None:
    conn.execute(
        "UPDATE bridges SET secret_hash = '', enabled = 0, state = 'quarantined' "
        "WHERE bridge_id = ?",
        (bridge_id,),
    )
    conn.commit()


def set_state(conn, bridge_id: str, state: str) -> None:
    conn.execute("UPDATE bridges SET state = ? WHERE bridge_id = ?", (state, bridge_id))
    conn.commit()


def set_enabled(conn, bridge_id: str, enabled: bool) -> None:
    conn.execute(
        "UPDATE bridges SET enabled = ? WHERE bridge_id = ?",
        (1 if enabled else 0, bridge_id),
    )
    conn.commit()


def bump_failures(conn, bridge_id: str) -> int:
    conn.execute(
        "UPDATE bridges SET consecutive_failures = consecutive_failures + 1 WHERE bridge_id = ?",
        (bridge_id,),
    )
    conn.commit()
    row = conn.execute(
        "SELECT consecutive_failures FROM bridges WHERE bridge_id = ?", (bridge_id,)
    ).fetchone()
    return row[0]


def clear_failures(conn, bridge_id: str) -> None:
    conn.execute(
        "UPDATE bridges SET consecutive_failures = 0 WHERE bridge_id = ?", (bridge_id,)
    )
    conn.commit()


def approve_caller(conn, bridge_id: str, user_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO whitelist (bridge_id, user_id, added_at) VALUES (?, ?, ?)",
        (bridge_id, user_id, int(time.time())),
    )
    conn.commit()


def revoke_caller(conn, bridge_id: str, user_id: int) -> None:
    conn.execute(
        "DELETE FROM whitelist WHERE bridge_id = ? AND user_id = ?",
        (bridge_id, user_id),
    )
    conn.commit()


def is_approved(conn, bridge_id: str, user_id: int) -> bool:
    row = conn.execute(
        "SELECT 1 FROM whitelist WHERE bridge_id = ? AND user_id = ?",
        (bridge_id, user_id),
    ).fetchone()
    return row is not None


def log_call_requested(conn, bridge_id: str, caller_id: int, number: str) -> int:
    cur = conn.execute(
        "INSERT INTO calls (bridge_id, caller_id, number, requested_at) VALUES (?, ?, ?, ?)",
        (bridge_id, caller_id, number, int(time.time())),
    )
    conn.commit()
    return cur.lastrowid


def log_call_dialing(conn, call_id: int) -> None:
    conn.execute(
        "UPDATE calls SET started_at = ? WHERE id = ?", (int(time.time()), call_id)
    )
    conn.commit()


def log_call_answered(conn, call_id: int) -> None:
    conn.execute(
        "UPDATE calls SET answered_at = ? WHERE id = ?", (int(time.time()), call_id)
    )
    conn.commit()


def log_call_end(conn, call_id: int, result: str = "completed") -> None:
    conn.execute(
        "UPDATE calls SET ended_at = ?, result = ? WHERE id = ?",
        (int(time.time()), result, call_id),
    )
    conn.commit()


def active_call_count(conn, bridge_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM calls WHERE bridge_id = ? AND ended_at IS NULL",
        (bridge_id,),
    ).fetchone()
    return row[0]


def recent_call_count(conn, bridge_id: str, caller_id: int, window: int = 3600) -> int:
    since = int(time.time()) - window
    row = conn.execute(
        "SELECT COUNT(*) FROM calls WHERE bridge_id = ? AND caller_id = ? AND requested_at >= ?",
        (bridge_id, caller_id, since),
    ).fetchone()
    return row[0]


def open_calls(conn, bridge_id: str):
    return conn.execute(
        "SELECT id, number, requested_at FROM calls WHERE bridge_id = ? AND ended_at IS NULL",
        (bridge_id,),
    ).fetchall()


def get_call(conn, call_id: int):
    return conn.execute(
        "SELECT id, bridge_id, caller_id, number, answered_at, ended_at FROM calls WHERE id = ?",
        (call_id,),
    ).fetchone()
