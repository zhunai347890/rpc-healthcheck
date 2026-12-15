# rpc-healthcheck

**Multi-chain RPC endpoint health and latency checker — read-only, concurrent, CI-ready.**

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg) ![Tests](https://github.com/zhunai347890/rpc-healthcheck/actions/workflows/ci.yml/badge.svg)

> ⚠️ **Safety first / 安全声明**
> Testnet, owned funds or explicitly authorized environments only. Never commit private keys, mnemonics or API keys.
> 仅限测试网、自有资金或获授权环境。绝不提交私钥、助记词或 API Key。不用于攻击、盗取或规避监管。

## Why this exists

An RPC endpoint can be down, slow, or silently serving the wrong chain. This tool probes endpoints with a single read-only `eth_chainId` call and tells you which ones are healthy — before your app or indexer does.

No API keys, no wallet, no dependencies beyond the Python standard library.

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
ethereum-sepolia       OK             616 ms  ok
base-sepolia           OK             495 ms  ok
arbitrum-sepolia       OK             369 ms  ok
optimism-sepolia       OK             494 ms  ok
polygon-amoy           OK             363 ms  ok
--------------------------------------------------------------
5/5 endpoints healthy
```

Example above is a real run against `examples/testnets.json` (2026-12-04); latency varies by network.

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

- `name`: label shown in the report
- `url`: HTTPS JSON-RPC endpoint
- `expected_chain_id`: decimal chain ID (see [chainlist.org](https://chainlist.org/))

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
| `--timeout` | `5.0` | Per-request timeout in seconds |
| `--workers` | `4` | Concurrent probe count |
| `--format` | `text` | `text` or `json` |
| `--strict` | off | Exit 1 when any endpoint is unhealthy |

Exit codes: `0` = success, `1` = unhealthy endpoint in strict mode, `2` = config error.

**Failure details**: the `DETAIL` column (also the JSON `detail` field) reports a readable reason —
`HTTP 429 Too Many Requests`, `HTTP 503 Service Unavailable`, `timeout after 5s`,
`connection error (gaierror, errno -3)`, or a JSON-RPC error message. Server-controlled text and
URLs are never echoed, so an API key in an authenticated RPC URL cannot leak into logs.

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
