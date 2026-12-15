# Changelog

All notable changes to this project are documented here.
This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) style.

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
