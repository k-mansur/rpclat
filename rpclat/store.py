"""SQLite persistence for probe runs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .probe import Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS probe_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    endpoint TEXT NOT NULL,
    url TEXT NOT NULL,
    samples INTEGER NOT NULL,
    failures INTEGER NOT NULL,
    p50_ms REAL,
    max_ms REAL,
    head_block INTEGER,
    lag INTEGER
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def save_run(conn: sqlite3.Connection, results: list[Result]) -> int:
    rows = [
        (r.endpoint.name, r.endpoint.url, r.total, r.failed, r.p50_ms, r.max_ms, r.head_block, r.lag)
        for r in results
    ]
    with conn:
        conn.executemany(
            "INSERT INTO probe_runs (endpoint, url, samples, failures, p50_ms, max_ms, head_block, lag)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def recent(conn: sqlite3.Connection, limit: int = 10) -> list[tuple]:
    cursor = conn.execute(
        "SELECT endpoint, p50_ms, lag FROM probe_runs ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    return cursor.fetchall()
