"""Latency and freshness probes for JSON-RPC endpoints."""

from __future__ import annotations

import json
import statistics
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TIMEOUT = 5.0
HEAD_METHOD = "eth_blockNumber"
USER_AGENT = "rpclat/0.1"


class ProbeError(RuntimeError):
    """Raised when an endpoint is unreachable or answers with garbage."""


@dataclass(frozen=True)
class Endpoint:
    name: str
    url: str


@dataclass
class Result:
    endpoint: Endpoint
    latencies_ms: list[float] = field(default_factory=list)
    failed: int = 0
    head_block: int | None = None
    lag: int | None = None
    error: str | None = None

    @property
    def ok(self) -> int:
        return len(self.latencies_ms)

    @property
    def total(self) -> int:
        return self.ok + self.failed

    @property
    def p50_ms(self) -> float | None:
        return statistics.median(self.latencies_ms) if self.latencies_ms else None

    @property
    def max_ms(self) -> float | None:
        return max(self.latencies_ms) if self.latencies_ms else None


def parse_endpoints(text: str) -> list[Endpoint]:
    endpoints: list[Endpoint] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or not parts[1].startswith(("http://", "https://")):
            raise ValueError(f"line {lineno}: expected '<name> <http url>'")
        endpoints.append(Endpoint(parts[0], parts[1]))
    if not endpoints:
        raise ValueError("endpoint file is empty")
    return endpoints


def load_endpoints(path: Path) -> list[Endpoint]:
    return parse_endpoints(path.read_text(encoding="utf-8"))


def _post(url: str, payload: dict, timeout: float) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ProbeError(str(exc)) from exc


def block_number(url: str, timeout: float = DEFAULT_TIMEOUT) -> int:
    payload = {"jsonrpc": "2.0", "id": 1, "method": HEAD_METHOD, "params": []}
    data = _post(url, payload, timeout)
    if "error" in data:
        raise ProbeError(str(data["error"]))
    try:
        return int(data["result"], 16)
    except (KeyError, TypeError, ValueError) as exc:
        raise ProbeError(f"bad block number: {data!r}") from exc


def measure(endpoint: Endpoint, samples: int = 5, timeout: float = DEFAULT_TIMEOUT) -> Result:
    result = Result(endpoint)
    for _ in range(samples):
        started = time.perf_counter()
        try:
            result.head_block = block_number(endpoint.url, timeout)
        except ProbeError as exc:
            result.failed += 1
            result.error = str(exc)
            continue
        elapsed = (time.perf_counter() - started) * 1000.0
        result.latencies_ms.append(round(elapsed, 2))
    return result


def apply_freshness(results: list[Result]) -> int | None:
    heads = [r.head_block for r in results if r.head_block is not None]
    if not heads:
        return None
    best = max(heads)
    for result in results:
        if result.head_block is None:
            result.lag = None
        else:
            result.lag = best - result.head_block
    return best
