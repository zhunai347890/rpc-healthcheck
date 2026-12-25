# rpc-healthcheck

**Multi-chain RPC endpoint health and latency checker — read-only, concurrent, CI-ready.**

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg) ![Tests](https://github.com/zhunai347890/rpc-healthcheck/actions/workflows/ci.yml/badge.svg)

> ⚠️ **Safety first / 安全声明**
> Testnet, owned funds or explicitly authorized environments only. Never commit private keys, mnemonics or API keys.
> 仅限测试网、自有资金或获授权环境。绝不提交私钥、助记词或 API Key。不用于攻击、盗取或规避监管。

## Why this exists

An RPC endpoint can be down, slow, or silently serving the wrong chain. This tool probes endpoints with a single read-only `eth_chainId` call and tells you which ones are healthy — before your app or indexer does.

No API keys, no wallet, no dependencies beyond the Python standard library.

Requests send a descriptive `User-Agent` (`rpc-healthcheck/<version>`). Several public providers sit
behind WAF rules that answer Python's default `Python-urllib/3.x` agent with `HTTP 403` — for example
`sepolia.drpc.org` and `1rpc.io/sepolia` both returned 403 before this header was added and 200 after.

## Features

- **Multi-chain**: check Ethereum, Base, Arbitrum, Optimism, Polygon and any EVM chain in one run.
- **Concurrent**: probes run in parallel (configurable `--workers`), so 50 endpoints don't take 50×5s.
- **Chain-id consistency**: verifies the endpoint actually serves the chain you expect, not just that it responds.
- **Two output modes**: human-readable table for terminals, JSON for cron/CI artifacts.
- **CI-ready exit codes**: `--strict` exits 1 if any endpoint is unhealthy — drop it straight into a health gate.
- **Read-only**: sends only `eth_chainId`. Cannot move funds or read wallet state.

## Quick start

```bash
git clone https://github.com/zhunai347890/rpc-healthcheck.git
cd rpc-healthcheck

# Check 5 public testnet endpoints
python src/rpc_healthcheck.py --config examples/testnets.json

# JSON output for scripts / CI
python src/rpc_healthcheck.py --config examples/testnets.json --format json

# Fail the job if any endpoint is down
python src/rpc_healthcheck.py --config examples/testnets.json --strict
```

Example terminal output:

```text
ENDPOINT               STATUS      LATENCY  DETAIL
--------------------------------------------------------------
ethereum-sepolia       OK             727 ms  ok
base-sepolia           OK            1158 ms  ok
arbitrum-sepolia       OK             969 ms  ok
optimism-sepolia       OK             974 ms  ok
polygon-amoy           OK             929 ms  ok
--------------------------------------------------------------
5/5 endpoints healthy
```

Example above is a real run against `examples/testnets.json` (2026-12-25); latency varies by network.

## Configuration

JSON array of endpoints:

```json
[
  {
    "name": "ethereum-sepolia",
    "url": "https://ethereum-sepolia-rpc.publicnode.com",
    "expected_chain_id": 11155111
  }
]
```

- `name`: label shown in the report (required, non-empty)
- `url`: `https://` or `http://` JSON-RPC endpoint (other schemes such as `file://` are rejected)
- `expected_chain_id`: decimal chain ID as an integer (see [chainlist.org](https://chainlist.org/)); a quoted numeric string like `"11155111"` is accepted and converted

Unknown fields are rejected instead of silently ignored, and an empty array is a config error — a
mistyped key or an empty endpoint list can never make `--strict` pass without probing anything.

The bundled default `examples/endpoints.json` probes `https://sepolia.drpc.org` (chain 11155111), so
`python src/rpc_healthcheck.py` with no arguments works out of the box. `rpc.sepolia.org`, which the
example used previously, stopped answering JSON-RPC (HTTP 404 as of 2026-12-25).

See [`examples/testnets.json`](examples/testnets.json) for a ready-to-use multi-chain config.

**Authenticated providers / 认证型节点**: put the secret in an environment variable and reference it as `${VAR}` in the config — no key is ever stored in the file. An unset variable fails fast with a config error (exit code 2).

```json
[
  {
    "name": "sepolia-private",
    "url": "https://sepolia.example.org/v3/${RPC_API_KEY}",
    "expected_chain_id": 11155111
  }
]
```

```bash
export RPC_API_KEY="your-key-here"   # set in your shell / CI secret store, never in the repo
python src/rpc_healthcheck.py --config endpoints.json
```

通过环境变量注入密钥（CI 用 Secret 存储），配置文件里只保留占位符；变量未设置时直接报错退出，不会带着残缺 URL 去请求。

## Options

| Flag | Default | Meaning |
| --- | --- | --- |
| `--config` | `examples/endpoints.json` | Path to endpoint JSON |
| `--timeout` | `5.0` (or `TIMEOUT_SECONDS` env) | Per-request timeout in seconds; must be > 0. The flag overrides the env var |
| `--workers` | `4` | Concurrent probe count; must be >= 1 |
| `--format` | `text` | `text` or `json` |
| `--strict` | off | Exit 1 when any endpoint is unhealthy |

Exit codes: `0` = success, `1` = unhealthy endpoint in strict mode, `2` = config or option error
(missing/unreadable config, invalid field, empty endpoint list, non-http(s) URL, non-positive timeout or workers).

Environment: `TIMEOUT_SECONDS` sets the default timeout when `--timeout` is not passed (see `.env.example`).
The tool reads it from the process environment — it does not load `.env` files itself; export it in your
shell or CI before running.

**Failure details**: the `DETAIL` column (also the JSON `detail` field) explains each failure:

| Situation | Reported detail |
| --- | --- |
| Wrong chain behind the URL | `chain id mismatch (expected 1, got 11155111)` |
| Node returned no `result` | `missing result in response` |
| `result` is not a hex quantity | `invalid chain id in response` |
| JSON-RPC error object | `rpc error: <message>` (truncated to 120 characters) |
| HTTP status | `HTTP 429 Too Many Requests` — phrase taken from Python's local `HTTPStatus`, never from the server |
| Network failure | `timeout after 5s`, `connection error (gaierror, errno -3)` |

The request URL is never echoed, and transport-level diagnostics never repeat server-supplied text,
so an API key in an authenticated RPC URL cannot leak into logs. JSON-RPC error messages returned by
the node are the one exception — they are the most useful diagnostic when a provider rejects a call,
and are shown truncated.

## Use with cron

```cron
*/15 * * * * cd /path/to/rpc-healthcheck && python src/rpc_healthcheck.py --config /path/to/endpoints.json --format json >> /var/log/rpc-health.jsonl 2>&1
```

## Safety

The checker sends only `eth_chainId`. It cannot move funds, sign transactions, or read wallet state. No private keys or mnemonics are ever handled.

## Roadmap

- [x] Core framework, tests and documentation
- [x] Concurrent probing and CI exit codes
- [ ] Optional latency history / trend output
- [ ] Community feedback and issue-driven improvements

## Contributing

Issues and pull requests are welcome. Keep changes small, documented and testnet-safe.
Read [SECURITY.md](SECURITY.md) before opening a PR.

## Support

If this tool saves you debugging time, voluntary onchain contributions are welcome. Addresses for BTC / TRON / EVM / Solana and network notes: [web3-toolkit/docs/SUPPORT.md](https://github.com/zhunai347890/web3-toolkit/blob/main/docs/SUPPORT.md). Plain transfer only — no signing, no approval.

## License

[MIT](LICENSE) © 2026 Zhunai · Onchain Labs
