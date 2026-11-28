# rpc-healthcheck

**Multi-chain RPC endpoint health and latency checker.**

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg) ![Status](https://img.shields.io/badge/Status-active-green.svg)

> ⚠️ **Safety first / 安全声明**
> Testnet, owned funds or explicitly authorized environments only. Never commit private keys, mnemonics or API keys.
> 仅限测试网、自有资金或获授权环境。绝不提交私钥、助记词或 API Key。不用于攻击、盗取或规避监管。


## Overview
Check a list of RPC endpoints with a read-only `eth_chainId` call, report latency and consistency, and keep a JSON snapshot for later comparison.

## Features
- Endpoint list from JSON config.
- Read-only JSON-RPC probe (no transaction methods).
- Latency and chain-id consistency report.
- JSON output suitable for cron or CI artifacts.
- No secrets required; public endpoints work out of the box.

## Quick start
```bash
git clone https://github.com/zhunai347890/rpc-healthcheck.git
cd rpc-healthcheck
python src/healthcheck.py --config examples/endpoints.json
```

## Configuration
Each entry: `{ "name": "...", "url": "https://...", "expected_chain_id": 11155111 }`.
Use environment variables for any authenticated endpoint URL; never commit it.

## Safety
The checker sends only `eth_chainId`. It cannot move funds and does not read wallet state.


## Roadmap
- [ ] Core framework and documentation
- [ ] Community feedback and issue-driven improvements
- [ ] Optional provider adapters (testnet first)

## Contributing
Issues and pull requests are welcome. Keep changes small, documented and testnet-safe.
Read [SECURITY.md](SECURITY.md) before opening a PR.

## License
[MIT](LICENSE) © 2026 Zhunai · Onchain Labs
