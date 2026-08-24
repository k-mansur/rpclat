"""Command line entry point for rpclat."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .probe import Result, apply_freshness, load_endpoints, measure
from .store import connect, save_run

HEADER = f"{'endpoint':<18}{'ok':>4}{'fail':>6}{'p50 ms':>10}{'max ms':>10}{'head':>12}{'lag':>6}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rpclat",
        description="Probe JSON-RPC latency and block freshness across endpoints.",
    )
    parser.add_argument("endpoints", type=Path, help="file with '<name> <url>' per line")
    parser.add_argument("--samples", type=int, default=5, help="requests per endpoint (default 5)")
    parser.add_argument("--timeout", type=float, default=5.0, help="per-request timeout in seconds")
    parser.add_argument("--db", type=Path, help="append results to this sqlite file")
    parser.add_argument("--json", action="store_true", help="print a JSON report instead of a table")
    return parser


def format_row(result: Result) -> str:
    p50 = "-" if result.p50_ms is None else format(result.p50_ms, ".1f")
    peak = "-" if result.max_ms is None else format(result.max_ms, ".1f")
    head = "-" if result.head_block is None else str(result.head_block)
    lag = "-" if result.lag is None else str(result.lag)
    name = result.endpoint.name
    return f"{name:<18}{result.ok:>4}{result.failed:>6}{p50:>10}{peak:>10}{head:>12}{lag:>6}"


def render(results: list[Result]) -> str:
    lines = [HEADER]
    lines.extend(format_row(result) for result in results)
    return "\n".join(lines)


def to_json(results: list[Result]) -> str:
    payload = [
        {
            "endpoint": result.endpoint.name,
            "url": result.endpoint.url,
            "ok": result.ok,
            "failed": result.failed,
            "p50_ms": result.p50_ms,
            "max_ms": result.max_ms,
            "head_block": result.head_block,
            "lag": result.lag,
        }
        for result in results
    ]
    return json.dumps({"endpoints": payload}, indent=2)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.samples < 1:
        print("rpclat: --samples must be >= 1", file=sys.stderr)
        return 2
    try:
        endpoints = load_endpoints(args.endpoints)
    except (OSError, ValueError) as exc:
        print(f"rpclat: {exc}", file=sys.stderr)
        return 2
    results = [measure(endpoint, args.samples, args.timeout) for endpoint in endpoints]
    apply_freshness(results)
    print(to_json(results) if args.json else render(results))
    if args.db:
        with connect(args.db) as conn:
            save_run(conn, results)
    return 0 if any(result.ok for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
