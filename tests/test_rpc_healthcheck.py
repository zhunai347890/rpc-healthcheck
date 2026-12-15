"""Unit tests for RPC checker data models and helpers (no network calls)."""
import json
import os
import socket
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from src.rpc_healthcheck import (
    CheckResult,
    Endpoint,
    check,
    describe_exception,
    load_endpoints,
    render_text,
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


if __name__ == "__main__":
    unittest.main()
