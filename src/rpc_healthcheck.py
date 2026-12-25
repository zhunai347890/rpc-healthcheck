"""Read-only multi-chain RPC endpoint health checker.

Sends only `eth_chainId` — no transaction methods, no wallet state, no secrets.
Suitable for cron / CI health gates via its exit code.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from http import HTTPStatus
from pathlib import Path

_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

__version__ = "0.2.4"
# Some public providers sit behind WAF rules that reject Python's default
# "Python-urllib/3.x" agent with HTTP 403; a descriptive agent is accepted.
USER_AGENT = f"rpc-healthcheck/{__version__}"


def describe_exception(exc: Exception, timeout: float = 5.0) -> str:
    """Turn a network exception into a short, readable, leak-free detail string.

    A health checker is only useful if the failure reason is legible: callers
    need to tell a rate limit (429) from a server error (5xx), a timeout, or a
    DNS failure. This never echoes the request URL or any server-controlled
    text, so an API key embedded in an authenticated RPC URL cannot leak into
    logs or the JSON output.
    """
    if isinstance(exc, urllib.error.HTTPError):
        # Use the phrase from the local standard library, not the server's
        # reason phrase (server-supplied text could contain a URL).
        try:
            phrase = HTTPStatus(exc.code).phrase
        except ValueError:
            phrase = ""
        return f"HTTP {exc.code}" + (f" {phrase}" if phrase else "")
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return f"timeout after {timeout:g}s"
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return f"timeout after {timeout:g}s"
        if isinstance(reason, OSError) and reason.errno is not None:
            return f"connection error ({type(reason).__name__}, errno {reason.errno})"
        return f"connection error ({type(reason).__name__})"
    return type(exc).__name__


def expand_env(value: str) -> str:
    """Expand ${VAR} references; fail fast when a referenced variable is unset."""
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in os.environ:
            raise ValueError(f"environment variable {name} is not set")
        return os.environ[name]

    return _ENV_REF.sub(replace, value)


@dataclass
class Endpoint:
    name: str
    url: str
    expected_chain_id: int


@dataclass
class CheckResult:
    name: str
    ok: bool
    chain_id_hex: str | None
    latency_ms: float | None
    detail: str


def check(ep: Endpoint, timeout: float = 5.0) -> CheckResult:
    """Probe one endpoint with a read-only eth_chainId call."""
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}
    ).encode()
    req = urllib.request.Request(
        ep.url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
        latency = round((time.time() - t0) * 1000, 1)
        try:
            body = json.loads(raw)
        except ValueError:
            return CheckResult(ep.name, False, None, latency, "invalid JSON response")
        if not isinstance(body, dict):
            return CheckResult(ep.name, False, None, latency, "unexpected response shape")
        error = body.get("error")
        if error:
            message = error.get("message", "unknown error") if isinstance(error, dict) else str(error)
            return CheckResult(ep.name, False, None, latency, f"rpc error: {str(message)[:120]}")
        chain_hex = body.get("result")
        if not isinstance(chain_hex, str) or not chain_hex.strip():
            return CheckResult(ep.name, False, None, latency, "missing result in response")
        chain_hex = chain_hex.strip()
        try:
            actual_chain_id = int(chain_hex, 16)
        except ValueError:
            # Server-controlled text is not echoed back.
            return CheckResult(ep.name, False, None, latency, "invalid chain id in response")
        ok = actual_chain_id == ep.expected_chain_id
        detail = (
            "ok"
            if ok
            else f"chain id mismatch (expected {ep.expected_chain_id}, got {actual_chain_id})"
        )
        return CheckResult(ep.name, ok, chain_hex, latency, detail)
    except Exception as exc:
        return CheckResult(ep.name, False, None, None, describe_exception(exc, timeout))


def check_all(
    endpoints: list[Endpoint], timeout: float = 5.0, workers: int = 4
) -> list[CheckResult]:
    """Check endpoints concurrently; preserve input order in the result."""
    results: list[CheckResult | None] = [None] * len(endpoints)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(check, ep, timeout): i for i, ep in enumerate(endpoints)}
        for fut in as_completed(futures):
            results[futures[fut]] = fut.result()
    return [r for r in results if r is not None]


def render_text(results: list[CheckResult]) -> str:
    """Human-readable table for terminal use."""
    lines = [f"{'ENDPOINT':<22} {'STATUS':<8} {'LATENCY':>10}  DETAIL"]
    lines.append("-" * 62)
    for r in results:
        status = "OK" if r.ok else "FAIL"
        latency = f"{r.latency_ms:.0f} ms" if r.latency_ms is not None else "-"
        lines.append(f"{r.name:<22} {status:<8} {latency:>10}  {r.detail}")
    healthy = sum(1 for r in results if r.ok)
    lines.append("-" * 62)
    lines.append(f"{healthy}/{len(results)} endpoints healthy")
    return "\n".join(lines)


DEFAULT_TIMEOUT = 5.0
_ALLOWED_FIELDS = ("name", "url", "expected_chain_id")


def load_endpoints(path: Path) -> list[Endpoint]:
    """Load and validate an endpoint config file.

    Validation happens up front so a typo fails loudly (exit 2) instead of
    turning every probe into a misleading "chain id mismatch".
    """
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("config must be a JSON array")
    if not raw:
        raise ValueError("config contains no endpoints")
    endpoints = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"endpoint #{index}: each entry must be a JSON object")
        unknown = sorted(set(item) - set(_ALLOWED_FIELDS))
        if unknown:
            raise ValueError(
                f"endpoint #{index}: unknown field(s): {', '.join(unknown)} "
                f"(allowed: {', '.join(_ALLOWED_FIELDS)})"
            )
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"endpoint #{index}: 'name' must be a non-empty string")
        label = f"endpoint #{index} ({name})"
        url = item.get("url")
        if not isinstance(url, str) or not url.strip():
            raise ValueError(f"{label}: 'url' must be a non-empty string")
        url = expand_env(url.strip())
        if not url.lower().startswith(("http://", "https://")):
            # Never echoed: the URL may hold an API key.
            raise ValueError(f"{label}: 'url' must start with http:// or https://")
        chain_id = item.get("expected_chain_id")
        if isinstance(chain_id, str) and chain_id.strip().isdigit():
            # JSON has no comments/quoted-number convention; accept "11155111".
            chain_id = int(chain_id.strip())
        if isinstance(chain_id, bool) or not isinstance(chain_id, int) or chain_id <= 0:
            raise ValueError(
                f"{label}: 'expected_chain_id' must be a positive integer"
            )
        endpoints.append(Endpoint(name, url, chain_id))
    return endpoints


def resolve_timeout(cli_value: float | None) -> float:
    """Pick the timeout: explicit flag, then TIMEOUT_SECONDS, then 5.0."""
    if cli_value is not None:
        value, source = cli_value, "--timeout"
    else:
        raw = os.environ.get("TIMEOUT_SECONDS", "").strip()
        if not raw:
            return DEFAULT_TIMEOUT
        value, source = raw, "TIMEOUT_SECONDS"
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{source} must be a number") from None
    if not number > 0:
        raise ValueError(f"{source} must be greater than 0")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-chain RPC endpoint health checker")
    parser.add_argument("--config", default="examples/endpoints.json")
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help=f"per-request timeout in seconds (default: TIMEOUT_SECONDS env or {DEFAULT_TIMEOUT:g})",
    )
    parser.add_argument("--workers", type=int, default=4, help="concurrent probe count (>= 1)")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument(
        "--strict", action="store_true", help="exit 1 if any endpoint is unhealthy"
    )
    args = parser.parse_args(argv)

    path = Path(args.config)
    if not path.exists():
        print(f"Config not found: {path}\nSee examples/endpoints.json", file=sys.stderr)
        return 2
    try:
        endpoints = load_endpoints(path)
        timeout = resolve_timeout(args.timeout)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"Invalid config: {exc}", file=sys.stderr)
        return 2
    if args.workers < 1:
        print("Invalid option: --workers must be at least 1", file=sys.stderr)
        return 2

    results = check_all(endpoints, timeout=timeout, workers=args.workers)
    if args.format == "json":
        print(json.dumps({
            "checked": len(results),
            "healthy": sum(1 for r in results if r.ok),
            "results": [asdict(r) for r in results],
        }, indent=2, ensure_ascii=False))
    else:
        print(render_text(results))

    unhealthy = sum(1 for r in results if not r.ok)
    if args.strict and unhealthy:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
