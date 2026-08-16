"""Latency and block-freshness probes for JSON-RPC endpoints."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

DEFAULT_SAMPLES = 5
DEFAULT_TIMEOUT = 5.0
BLOCK_METHOD = "eth_blockNumber"
CHAIN_METHOD = "eth_chainId"


class ProbeError(RuntimeError):
    """Raised when an endpoint is unreachable or answers with an error."""


@dataclass(frozen=True)
class Endpoint:
    name: str
    url: str


@dataclass
class Sample:
    latency_ms: float
    block_number: int | None = None
    chain_id: int | None = None
    error: str | None = None


@dataclass
class EndpointReport:
    endpoint: Endpoint
    samples: list[Sample] = field(default_factory=list)

    @property
    def ok_latencies(self) -> list[float]:
        return [s.latency_ms for s in self.samples if s.error is None]

    @property
    def failures(self) -> int:
        return sum(1 for s in self.samples if s.error is not None)

    @property
    def head_block(self) -> int | None:
        blocks = [s.block_number for s in self.samples if s.block_number is not None]
        return max(blocks) if blocks else None

    @property
    def stale(self) -> bool:
        blocks = {s.block_number for s in self.samples if s.block_number is not None}
        return len(self.samples) > 1 and len(blocks) <= 1


def host_name(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return parts.hostname or parts.netloc or url


def parse_endpoints(text: str) -> list[Endpoint]:
    endpoints: list[Endpoint] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) == 1:
            url = parts[0]
            name = host_name(url)
        elif len(parts) == 2:
            name, url = parts
        else:
            raise ValueError(f"cannot parse endpoint line: {raw.strip()!r}")
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"unsupported scheme in {url!r}")
        endpoints.append(Endpoint(name=name, url=url))
    return endpoints


def build_request(method: str, params: list, request_id: int) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def post_json(url: str, payload: dict, timeout: float) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProbeError(str(exc)) from exc
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProbeError("endpoint returned a non-JSON body") from exc
    if not isinstance(decoded, dict):
        raise ProbeError("endpoint returned an unexpected payload")
    return decoded


def decode_quantity(payload: dict) -> int | None:
    result = payload.get("result")
    if not isinstance(result, str) or not result.startswith("0x"):
        return None
    try:
        return int(result, 16)
    except ValueError:
        return None


def json_error(payload: dict) -> str | None:
    error = payload.get("error")
    if not isinstance(error, dict):
        return None
    message = error.get("message")
    return message if isinstance(message, str) else "unspecified JSON-RPC error"


def percentile(ordered: list[float], pct: float) -> float:
    if not ordered:
        raise ValueError("percentile of an empty sequence")
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * (pct / 100.0)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def summarize(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    ordered = sorted(values)
    return {
        "min": round(ordered[0], 2),
        "median": round(percentile(ordered, 50), 2),
        "p95": round(percentile(ordered, 95), 2),
        "max": round(ordered[-1], 2),
    }


def probe_endpoint(
    endpoint: Endpoint,
    samples: int = DEFAULT_SAMPLES,
    timeout: float = DEFAULT_TIMEOUT,
    first_id: int = 1,
) -> EndpointReport:
    report = EndpointReport(endpoint=endpoint)
    for offset in range(samples):
        request_id = first_id + offset
        started = time.perf_counter()
        try:
            head = post_json(endpoint.url, build_request(BLOCK_METHOD, [], request_id), timeout)
            chain = post_json(endpoint.url, build_request(CHAIN_METHOD, [], request_id), timeout)
        except ProbeError as exc:
            elapsed = (time.perf_counter() - started) * 1000.0
            report.samples.append(Sample(latency_ms=round(elapsed, 2), error=str(exc)))
            continue
        elapsed = (time.perf_counter() - started) * 1000.0
        report.samples.append(
            Sample(
                latency_ms=round(elapsed, 2),
                block_number=decode_quantity(head),
                chain_id=decode_quantity(chain),
                error=json_error(head) or json_error(chain),
            )
        )
    return report


def format_report(reports: list[EndpointReport]) -> str:
    width = max((len(r.endpoint.name) for r in reports), default=8)
    lines = [
        f"{'endpoint'.ljust(width)}  {'min':>8}  {'median':>8}  {'p95':>8}  {'block':>10}  fail"
    ]
    for report in reports:
        stats = summarize(report.ok_latencies)
        block = report.head_block
        block_text = str(block) if block is not None else "-"
        flag = " stale" if report.stale else ""
        lines.append(
            f"{report.endpoint.name.ljust(width)}  "
            f"{stats.get('min', 0.0):8.2f}  {stats.get('median', 0.0):8.2f}  "
            f"{stats.get('p95', 0.0):8.2f}  {block_text:>10}  {report.failures}{flag}"
        )
    return "\n".join(lines)
