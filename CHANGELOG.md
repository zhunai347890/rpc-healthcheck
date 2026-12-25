# Changelog

All notable changes to this project are documented here.
This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) style.

## [0.2.4] - 2026-12-25

### Fixed
- A quoted numeric chain id in the config (e.g. `"expected_chain_id": "11155111"`) made every probe report `chain id mismatch` even on a healthy endpoint. Numeric strings are now converted; anything that is not a positive integer fails with exit 2 and names the offending entry.
- Chain-id mismatches now show both values: `chain id mismatch (expected 1, got 11155111)` instead of a bare `chain id mismatch`, so you can see which chain the URL actually serves.
- A response with no `result` is reported as `missing result in response` rather than a false mismatch; a non-hex `result` is reported as `invalid chain id in response` without echoing it.
- `--timeout 0` / negative values produced `BlockingIOError` / bare `ValueError`; timeouts must now be > 0, and `--workers` must be >= 1, else exit 2 with a clear message.
- `TIMEOUT_SECONDS` from `.env.example` was never read; it now supplies the default timeout and is validated. The flag still wins.
- README no longer claims server text is never echoed: HTTP phrases come from the local `HTTPStatus` table, but JSON-RPC error messages are shown (truncated to 120 chars) because they are the key diagnostic.

### Changed
- Requests now send `User-Agent: rpc-healthcheck/<version>`. Verified 2026-12-25: `sepolia.drpc.org` and `1rpc.io/sepolia` return `HTTP 403` to Python's default `Python-urllib` agent and `200` with this header, so the checker previously failed on working endpoints.
- `examples/endpoints.json` now points at `https://sepolia.drpc.org`; the old `rpc.sepolia.org` returns HTTP 404 for JSON-RPC calls. A bare `python src/rpc_healthcheck.py` is healthy again.
- Config validation up front: unknown fields are rejected by name, names must be non-empty, and URLs must be `http://` or `https://` (`file://` configs were previously fetched from local disk).
- An empty endpoint array is now a config error (exit 2); previously `--strict` exited 0 after checking nothing.
- Tests extended from 15 to 35 (offline mocks and temp config files only); new tests pin the `User-Agent` header, assert only `eth_chainId` is sent, and load both shipped example configs.

## [0.2.3] - 2026-12-15

### Fixed
- Network failures now report a legible reason instead of a bare exception class name: HTTP status + standard phrase (e.g. `HTTP 429 Too Many Requests`), `timeout after Ns`, or `connection error (...)`. Previously all failures showed only `HTTPError` / `URLError` / `TimeoutError`, which hid rate limits and server errors.
- Diagnostics never echo the request URL or server-controlled text, so an API key embedded in an authenticated RPC URL cannot leak into logs or JSON output.
- Tests extended from 9 to 15 (offline mocks only, no network calls).

## [0.2.2] - 2026-12-13

### Added
- `Support` section linking to the validated onchain address page.

## [0.2.1] - 2026-12-04

### Added
- `${VAR}` environment-variable references in endpoint URLs, so authenticated RPC keys stay out of config files. Unset variables fail with a config error (exit 2).

### Fixed
- JSON-RPC error responses were reported as "chain id mismatch"; they now report the actual RPC error message.
- Non-JSON responses (e.g. an HTML reverse-proxy page) now report "invalid JSON response" instead of an opaque exception name.
- README example output refreshed from a live 5/5 healthy run; documented the environment-variable workflow.
- Tests extended from 5 to 9 (offline mocks only, no network calls).

## [0.2.0] - 2026-12-04

### Added
- Concurrent probing via `--workers` (default 4) with input-order preservation.
- `--timeout`, `--format text|json` and `--strict` (CI health-gate exit code).
- Human-readable table renderer and `load_endpoints()` config validation.
- Ready-to-use `examples/testnets.json` covering 5 public testnet RPCs.
- Tests for the renderer and config loader (5 tests total, all passing).

### Fixed
- README quick-start command referenced a non-existent `src/healthcheck.py`; now `src/rpc_healthcheck.py`.

## [0.1.0] - 2026-11-28

### Added
- Initial documentation and safety policy (EN/中文).
- Core framework skeleton with dry-run default.
- Example configuration and `.env.example`.
- MIT license and `.gitignore`.
- Unit tests for the core data model and dry-run behavior.

### Notes
- No network adapter, no signing code, no private key handling.
- Testnet and authorized environments only.
