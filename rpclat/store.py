"""Small sqlite3 history of probe runs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .probe import EndpointReport, summarize

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    endpoint TEXT NOT NULL,
    samples INTEGER NOT NULL,
    failures INTEGER NOT NULL,
    head_block INTEGER,
    median_ms REAL
);
"""


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    return connection


def record_run(connection: sqlite3.Connection, reports: list[EndpointReport]) -> int:
    rows = []
    for report in reports:
        stats = summarize(report.ok_latencies)
        rows.append(
            (
                report.endpoint.name,
                len(report.samples),
                report.failures,
                report.head_block,
                stats.get("median"),
            )
        )
    with connection:
        connection.executemany(
            "INSERT INTO runs (endpoint, samples, failures, head_block, median_ms)"
            " VALUES (?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def recent_runs(connection: sqlite3.Connection, limit: int = 20) -> list[sqlite3.Row]:
    connection.row_factory = sqlite3.Row
    cursor = connection.execute(
        "SELECT endpoint, samples, failures, head_block, median_ms, recorded_at"
        " FROM runs ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    return list(cursor)
