import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS bridges (
    bridge_id TEXT PRIMARY KEY,
    owner_id INTEGER NOT NULL,
    secret_hash TEXT NOT NULL,
