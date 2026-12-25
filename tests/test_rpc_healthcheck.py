"""Unit tests for RPC checker data models and helpers (no network calls)."""
import contextlib
import io
import json
import os
import socket
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from src.rpc_healthcheck import (
    USER_AGENT,
    CheckResult,
    Endpoint,
    check,
    describe_exception,
    load_endpoints,
    main,
    render_text,
    resolve_timeout,
)


class _FakeResponse:
    """Minimal urlopen() response context manager for offline tests."""

    def __init__(self, payload: bytes):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._payload


class TestModels(unittest.TestCase):
    def test_endpoint_construction(self):
        ep = Endpoint("local", "http://127.0.0.1:8545", 11155111)
        self.assertEqual(ep.name, "local")
        self.assertEqual(ep.expected_chain_id, 11155111)

    def test_check_result_flags(self):
        ok = CheckResult("a", True, "0xaa36a7", 12.5, "ok")
        bad = CheckResult("b", False, None, None, "timeout")
        self.assertTrue(ok.ok)
        self.assertFalse(bad.ok)
        self.assertIsNone(bad.latency_ms)


class TestHelpers(unittest.TestCase):
    def test_render_text_summary(self):
        rows = [
            CheckResult("alpha", True, "0xaa36a7", 20.0, "ok"),
            CheckResult("beta", False, None, None, "timeout"),
        ]
        out = render_text(rows)
        self.assertIn("alpha", out)
        self.assertIn("1/2 endpoints healthy", out)
        self.assertIn("OK", out)
        self.assertIn("FAIL", out)

    def test_load_endpoints_valid(self):
        payload = [{"name": "local", "url": "http://127.0.0.1:8545", "expected_chain_id": 1}]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "endpoints.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            eps = load_endpoints(p)
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].expected_chain_id, 1)

    def test_load_endpoints_rejects_non_array(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text('{"name": "not an array"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_endpoints(p)


class TestConfigSecrets(unittest.TestCase):
    def test_load_endpoints_expands_environment_variable(self):
        payload = [
            {"name": "private", "url": "https://rpc.example/${RPC_TOKEN}", "expected_chain_id": 1}
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "endpoints.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            with patch.dict(os.environ, {"RPC_TOKEN": "abc123"}):
                eps = load_endpoints(p)
        self.assertEqual(eps[0].url, "https://rpc.example/abc123")

    def test_load_endpoints_rejects_unset_environment_variable(self):
        payload = [
            {"name": "private", "url": "https://rpc.example/${RPC_TOKEN}", "expected_chain_id": 1}
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "endpoints.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError):
                    load_endpoints(p)


class TestResponseHandling(unittest.TestCase):
    def test_check_reports_json_rpc_error_detail(self):
        payload = json.dumps({
            "jsonrpc": "2.0", "id": 1,
            "error": {"code": -32601, "message": "Method not found"},
        }).encode()
        with patch("src.rpc_healthcheck.urllib.request.urlopen", return_value=_FakeResponse(payload)):
            result = check(Endpoint("bad", "https://example.invalid/rpc", 1))
        self.assertFalse(result.ok)
        self.assertIsNone(result.chain_id_hex)
        self.assertIn("rpc error", result.detail)
        self.assertIn("Method not found", result.detail)

    def test_check_reports_invalid_json_detail(self):
        with patch(
            "src.rpc_healthcheck.urllib.request.urlopen",
            return_value=_FakeResponse(b"<html>reverse proxy</html>"),
        ):
            result = check(Endpoint("bad", "https://example.invalid/rpc", 1))
        self.assertFalse(result.ok)
        self.assertEqual(result.detail, "invalid JSON response")


class TestErrorDiagnostics(unittest.TestCase):
    """Network failures must report a legible reason, never a bare class name."""

    def test_http_error_reports_status_and_standard_phrase(self):
        exc = urllib.error.HTTPError(
            "https://rpc.example/v3/SECRET", 429, "server-controlled text", {}, None
        )
        detail = describe_exception(exc, 5.0)
        self.assertIn("HTTP 429", detail)
        self.assertIn("Too Many Requests", detail)
        # Neither the URL nor the server-controlled message may leak.
        self.assertNotIn("SECRET", detail)
        self.assertNotIn("server-controlled", detail)

    def test_http_error_unknown_code_has_no_server_text(self):
        exc = urllib.error.HTTPError("https://rpc.example", 599, "SECRET", {}, None)
        self.assertEqual(describe_exception(exc), "HTTP 599")

    def test_timeout_reports_duration(self):
        self.assertEqual(describe_exception(TimeoutError(), 7.0), "timeout after 7s")
        self.assertEqual(describe_exception(socket.timeout(), 2.5), "timeout after 2.5s")

    def test_urlerror_timeout_is_recognized(self):
        exc = urllib.error.URLError(socket.timeout())
        self.assertEqual(describe_exception(exc, 3.0), "timeout after 3s")

    def test_urlerror_dns_failure_reports_connection_error(self):
        exc = urllib.error.URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        detail = describe_exception(exc, 5.0)
        self.assertIn("connection error", detail)
        self.assertIn("gaierror", detail)
        self.assertIn("-3", detail)
        self.assertNotIn("name resolution", detail)

    def test_check_uses_diagnostics_for_http_failure(self):
        exc = urllib.error.HTTPError("https://rpc.example/KEY", 503, "", {}, None)
        with patch("src.rpc_healthcheck.urllib.request.urlopen", side_effect=exc):
            result = check(Endpoint("down", "https://rpc.example/KEY", 1), timeout=1.0)
        self.assertFalse(result.ok)
        self.assertIn("HTTP 503", result.detail)
        self.assertNotIn("KEY", result.detail)


class TestConfigValidation(unittest.TestCase):
    """A mistyped config must fail fast with exit 2, not mislabel healthy nodes."""

    def _load(self, payload):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "endpoints.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            return load_endpoints(p)

    def test_numeric_string_chain_id_is_accepted(self):
        eps = self._load([
            {"name": "quoted", "url": "https://rpc.example", "expected_chain_id": "11155111"}
        ])
        self.assertEqual(eps[0].expected_chain_id, 11155111)
        self.assertIsInstance(eps[0].expected_chain_id, int)

    def test_non_numeric_chain_id_is_rejected(self):
        for bad in ("sepolia", "", -1, 0, 1.5, True, None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self._load([
                        {"name": "x", "url": "https://rpc.example", "expected_chain_id": bad}
                    ])

    def test_unknown_field_is_named_in_error(self):
        with self.assertRaises(ValueError) as ctx:
            self._load([
                {"name": "x", "url": "https://rpc.example", "expected_chain_id": 1, "timeout": 3}
            ])
        self.assertIn("timeout", str(ctx.exception))

    def test_non_http_url_is_rejected_without_echoing_it(self):
        with self.assertRaises(ValueError) as ctx:
            self._load([
                {"name": "local", "url": "file:///etc/SECRETFILE", "expected_chain_id": 1}
            ])
        self.assertIn("http://", str(ctx.exception))
        self.assertNotIn("SECRETFILE", str(ctx.exception))

    def test_empty_config_is_rejected(self):
        with self.assertRaises(ValueError):
            self._load([])

    def test_missing_name_is_rejected(self):
        with self.assertRaises(ValueError):
            self._load([{"url": "https://rpc.example", "expected_chain_id": 1}])

    def test_unset_var_in_http_url_is_still_reported(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError) as ctx:
                self._load([
                    {"name": "p", "url": "https://rpc.example/${RPC_KEY}", "expected_chain_id": 1}
                ])
        self.assertIn("RPC_KEY", str(ctx.exception))


class TestTimeoutResolution(unittest.TestCase):
    def test_flag_wins_over_env(self):
        with patch.dict(os.environ, {"TIMEOUT_SECONDS": "9"}):
            self.assertEqual(resolve_timeout(2.5), 2.5)

    def test_env_used_when_flag_absent(self):
        with patch.dict(os.environ, {"TIMEOUT_SECONDS": " 9 "}):
            self.assertEqual(resolve_timeout(None), 9.0)

    def test_default_when_nothing_set(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_timeout(None), 5.0)

    def test_invalid_values_raise(self):
        for bad in ("abc", "0", "-3"):
            with self.subTest(bad=bad):
                with patch.dict(os.environ, {"TIMEOUT_SECONDS": bad}):
                    with self.assertRaises(ValueError):
                        resolve_timeout(None)
        for bad in (0.0, -1.0):
            with self.subTest(flag=bad):
                with self.assertRaises(ValueError):
                    resolve_timeout(bad)


class TestCliValidation(unittest.TestCase):
    @staticmethod
    def _run(argv):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(argv)
        return code, err.getvalue()

    def test_empty_config_exits_2_even_in_strict_mode(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "empty.json"
            p.write_text("[]", encoding="utf-8")
            code, err = self._run(["--config", str(p), "--strict"])
        self.assertEqual(code, 2)
        self.assertIn("no endpoints", err)

    def test_non_positive_timeout_exits_2(self):
        for bad in ("0", "-1"):
            with self.subTest(bad=bad):
                code, err = self._run(["--config", "examples/endpoints.json", "--timeout", bad])
                self.assertEqual(code, 2)
                self.assertIn("--timeout", err)

    def test_zero_workers_exits_2(self):
        code, err = self._run(["--config", "examples/endpoints.json", "--workers", "0"])
        self.assertEqual(code, 2)
        self.assertIn("--workers", err)


class TestRequestHeaders(unittest.TestCase):
    """Public WAFs block Python's default urllib agent with 403."""

    def test_check_sends_descriptive_user_agent(self):
        captured = {}
        ok_payload = json.dumps({"jsonrpc": "2.0", "id": 1, "result": "0xaa36a7"}).encode()

        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            return _FakeResponse(ok_payload)

        with patch("src.rpc_healthcheck.urllib.request.urlopen", side_effect=fake_urlopen):
            result = check(Endpoint("ep", "https://example.invalid/rpc", 11155111))
        self.assertTrue(result.ok)
        req = captured["req"]
        self.assertEqual(req.get_header("User-agent"), USER_AGENT)
        self.assertTrue(USER_AGENT.startswith("rpc-healthcheck/"))
        self.assertNotIn("Python-urllib", USER_AGENT)
        self.assertEqual(req.get_header("Content-type"), "application/json")

    def test_check_sends_only_eth_chainid(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["body"] = json.loads(req.data.decode())
            return _FakeResponse(json.dumps({"result": "0x1"}).encode())

        with patch("src.rpc_healthcheck.urllib.request.urlopen", side_effect=fake_urlopen):
            check(Endpoint("ep", "https://example.invalid/rpc", 1))
        self.assertEqual(captured["body"]["method"], "eth_chainId")
        self.assertEqual(captured["body"]["params"], [])

    def test_shipped_example_configs_load(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("endpoints.json", "testnets.json"):
            with self.subTest(config=name):
                eps = load_endpoints(root / "examples" / name)
                self.assertTrue(eps, f"{name} should define at least one endpoint")
                for ep in eps:
                    self.assertRegex(ep.url, r"^https://")
                    self.assertGreater(ep.expected_chain_id, 0)


class TestMismatchDiagnostics(unittest.TestCase):
    @staticmethod
    def _probe(response_body, expected=11155111):
        payload = json.dumps(response_body).encode()
        with patch("src.rpc_healthcheck.urllib.request.urlopen", return_value=_FakeResponse(payload)):
            return check(Endpoint("ep", "https://example.invalid/rpc", expected), timeout=1.0)

    def test_mismatch_reports_expected_and_actual_chain(self):
        result = self._probe({"jsonrpc": "2.0", "id": 1, "result": "0x1"})
        self.assertFalse(result.ok)
        self.assertEqual(result.detail, "chain id mismatch (expected 11155111, got 1)")

    def test_null_result_is_not_reported_as_mismatch(self):
        result = self._probe({"jsonrpc": "2.0", "id": 1, "result": None})
        self.assertFalse(result.ok)
        self.assertEqual(result.detail, "missing result in response")

    def test_non_hex_result_is_not_echoed(self):
        result = self._probe({"jsonrpc": "2.0", "id": 1, "result": "<html>SECRET</html>"})
        self.assertFalse(result.ok)
        self.assertEqual(result.detail, "invalid chain id in response")
        self.assertNotIn("SECRET", result.detail)


if __name__ == "__main__":
    unittest.main()
