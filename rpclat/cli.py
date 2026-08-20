"""Command line entry point for the JSON-RPC latency probe."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .probe import (
    DEFAULT_SAMPLES,
    DEFAULT_TIMEOUT,
    Endpoint,
    format_report,
    parse_endpoints,
    probe_endpoint,
)
from .store import connect, record_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rpclat",
        description="Measure JSON-RPC latency and block freshness.",
    )
    parser.add_argument("endpoints", type=Path, help="file with 'name url' lines")
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--db", type=Path, default=None, help="optional sqlite3 history file")
    return parser


def load_endpoints(path: Path) -> list[Endpoint]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"cannot read {path}: {exc}") from exc
    try:
        return parse_endpoints(text)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.samples < 1:
        print("samples must be at least 1", file=sys.stderr)
        return 2
    endpoints = load_endpoints(args.endpoints)
    if not endpoints:
        print("no endpoints found", file=sys.stderr)
        return 2
    reports = [
        probe_endpoint(endpoint, samples=args.samples, timeout=args.timeout)
        for endpoint in endpoints
    ]
    print(format_report(reports))
    if args.db is not None:
        connection = connect(args.db)
        try:
            record_run(connection, reports)
        finally:
            connection.close()
    return 0 if any(report.ok_latencies for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
