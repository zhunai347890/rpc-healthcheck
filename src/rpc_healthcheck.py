"""Read-only RPC endpoint health checker."""
from __future__ import annotations

import argparse
import json
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path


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
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}).encode()
    req = urllib.request.Request(ep.url, data=payload, headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        latency = round((time.time() - t0) * 1000, 1)
        chain_hex = str(body.get("result", ""))
        ok = int(chain_hex, 16) == ep.expected_chain_id if chain_hex else False
        return CheckResult(ep.name, ok, chain_hex, latency, "ok" if ok else "chain id mismatch")
    except Exception as exc:
        return CheckResult(ep.name, False, None, None, type(exc).__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="RPC endpoint health checker")
    parser.add_argument("--config", default="examples/endpoints.json")
    args = parser.parse_args()
    path = Path(args.config)
    if not path.exists():
        print("No config. See examples/endpoints.json")
        return
    endpoints = [Endpoint(**x) for x in json.loads(path.read_text(encoding="utf-8"))]
    results = [check(ep) for ep in endpoints]
    print(json.dumps({"checked": len(results), "healthy": sum(1 for r in results if r.ok),
                      "results": [asdict(r) for r in results]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
