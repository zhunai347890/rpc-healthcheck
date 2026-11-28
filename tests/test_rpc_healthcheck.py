"""Unit tests for RPC checker data models (no network calls)."""
import unittest

from src.rpc_healthcheck import CheckResult, Endpoint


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


if __name__ == "__main__":
    unittest.main()
