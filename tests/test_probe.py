import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from rpclat import cli, probe, store


class ParseEndpointsTest(unittest.TestCase):
    def test_reads_named_lines(self):
        endpoints = probe.parse_endpoints("# comment\nlocal http://localhost:8545\n")
        self.assertEqual([e.name for e in endpoints], ["local"])

    def test_rejects_bad_url(self):
        with self.assertRaises(ValueError):
            probe.parse_endpoints("local localhost:8545")

    def test_rejects_empty_file(self):
        with self.assertRaises(ValueError):
            probe.parse_endpoints("\n# only comments\n")


class ResultStatsTest(unittest.TestCase):
    def test_median_and_max(self):
        result = probe.Result(probe.Endpoint("local", "http://localhost:8545"))
        result.latencies_ms = [10.0, 30.0, 20.0]
        self.assertEqual(result.p50_ms, 20.0)
        self.assertEqual(result.max_ms, 30.0)
        self.assertEqual(result.ok, 3)

    def test_empty_result(self):
        result = probe.Result(probe.Endpoint("local", "http://localhost:8545"))
        self.assertIsNone(result.p50_ms)
        self.assertEqual(result.total, 0)


class FreshnessTest(unittest.TestCase):
    def test_lag_is_relative_to_best_head(self):
        fresh = probe.Result(probe.Endpoint("a", "http://localhost:8545"), head_block=100)
        stale = probe.Result(probe.Endpoint("b", "http://localhost:8546"), head_block=94)
        best = probe.apply_freshness([fresh, stale])
        self.assertEqual(best, 100)
        self.assertEqual(fresh.lag, 0)
        self.assertEqual(stale.lag, 6)

    def test_no_heads(self):
        self.assertIsNone(probe.apply_freshness([]))

    def test_dead_node_keeps_null_lag(self):
        dead = probe.Result(probe.Endpoint("dead", "http://localhost:8547"), failed=3)
        fresh = probe.Result(probe.Endpoint("a", "http://localhost:8545"), head_block=100)
        self.assertEqual(probe.apply_freshness([dead, fresh]), 100)
        self.assertIsNone(dead.lag)


class StoreTest(unittest.TestCase):
    def test_roundtrip(self):
        result = probe.Result(probe.Endpoint("local", "http://localhost:8545"), latencies_ms=[12.5])
        result.lag = 2
        with tempfile.TemporaryDirectory() as tmp:
            conn = store.connect(Path(tmp) / "runs.db")
            self.assertEqual(store.save_run(conn, [result]), 1)
            rows = store.recent(conn, limit=5)
            conn.close()
        self.assertEqual(rows[0][0], "local")
        self.assertEqual(rows[0][2], 2)


class CliTest(unittest.TestCase):
    def _fake_measure(self, endpoint, samples=5, timeout=5.0):
        return probe.Result(endpoint, latencies_ms=[5.0])

    def test_json_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "endpoints.txt"
            path.write_text("local http://localhost:8545\n", encoding="utf-8")
            out = io.StringIO()
            with mock.patch.object(cli, "measure", self._fake_measure), redirect_stdout(out):
                code = cli.main([str(path), "--json", "--samples", "1"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["endpoints"][0]["ok"], 1)

    def test_bad_samples(self):
        self.assertEqual(cli.main(["missing.txt", "--samples", "0"]), 2)

    def test_table_row_uses_dashes(self):
        result = probe.Result(probe.Endpoint("dead", "http://localhost:8547"), failed=2)
        self.assertIn("dead", cli.format_row(result))
        self.assertIn("-", cli.format_row(result))
