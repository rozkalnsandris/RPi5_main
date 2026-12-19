#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/network-health.py"
spec = importlib.util.spec_from_file_location("network_health", SCRIPT)
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)

BASE = {"gateway_ipv4": "10.77.0.1", "adguard_ipv4": "10.77.0.2"}
REPLY = """;; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 123
;; flags: qr rd ra; QUERY: 1, ANSWER: 1, AUTHORITY: 0, ADDITIONAL: 0

;; ANSWER SECTION:
example.org. 300 IN A 192.0.2.1
"""
GOOD = ((1, 10),) * 6
MIXED = ((0, 2000), (1, 50), (1, 50), (None, 5), (1, 10), (0, 100))


class NetworkHealthTest(unittest.TestCase):
    def test_strict_binding(self):
        self.assertEqual(mod.binding(json.dumps(BASE)), BASE)
        for obj in ({**BASE, "extra": "private-value"}, {**BASE, "gateway_ipv4": "8.8.8.8"},
                    {**BASE, "gateway_ipv4": "127.0.0.1"},
                    {**BASE, "gateway_ipv4": BASE["adguard_ipv4"]},
                    {**BASE, "gateway_ipv4": "10.1.1.1;echo"}, {"gateway_ipv4": "10.1.1.1"}):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                mod.binding(json.dumps(obj))
        with self.assertRaises(ValueError):
            mod.binding('{"gateway_ipv4":"10.1.1.1","gateway_ipv4":"10.1.1.2","adguard_ipv4":"10.1.1.3"}')

    def test_six_independent_targets_and_no_udp_fallback(self):
        commands = mod.commands(BASE)
        self.assertEqual(len(commands), 6)
        self.assertEqual(len(set(mod.CHECKS)), 6)
        self.assertEqual([x[-1] for x in commands[:3]], [BASE["gateway_ipv4"], "1.1.1.1", "8.8.8.8"])
        self.assertIn("@" + BASE["adguard_ipv4"], commands[3])
        self.assertIn("@" + BASE["adguard_ipv4"], commands[4])
        self.assertIn("@1.1.1.1", commands[5])
        for cmd in commands[3:]:
            self.assertIn("-r", cmd)
            self.assertIn("example.org.", cmd)
            self.assertIn("+tries=1", cmd)
            self.assertIn("+time=2", cmd)
            self.assertIn("+ignore", cmd)
        self.assertIn("+notcp", commands[3])
        self.assertIn("+tcp", commands[4])
        self.assertIn("+notcp", commands[5])

    def test_dns_validation(self):
        self.assertEqual(mod.dns_result(0, REPLY), 1)
        for reply in (REPLY.replace("NOERROR", "SERVFAIL"), REPLY.replace("qr rd", "qr tc rd"),
                      REPLY.replace("192.0.2.1", "0.0.0.0"),
                      REPLY.replace("IN A", "IN TXT"), REPLY.replace("192.0.2.1", "999.1.2.3")):
            self.assertEqual(mod.dns_result(0, reply), 0)
        self.assertIsNone(mod.dns_result(0, "invalid response"))
        self.assertIsNone(mod.dns_result(1, REPLY))
        self.assertEqual(mod.dns_result(9, ""), 0)

    def test_probe_runner_unknown_distinct_from_failure(self):
        cmd = mod.commands(BASE)[0]
        for code, expected in ((0, 1), (1, 0), (2, None)):
            with patch.object(mod.subprocess, "run", return_value=subprocess.CompletedProcess(cmd, code, "", "")) as run:
                self.assertEqual(mod.probe(cmd)[0], expected)
                self.assertEqual(run.call_args.kwargs["timeout"], 3)
                self.assertEqual(run.call_args.args[0], cmd)
        for exc in (FileNotFoundError(), subprocess.TimeoutExpired(cmd, 3)):
            with patch.object(mod.subprocess, "run", side_effect=exc):
                self.assertIsNone(mod.probe(cmd)[0])

    def test_bounded_sqlite_retention_and_read_only_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            t = 2_000_000_000_000
            db = mod.open_writer(path)
            self.assertEqual(db.execute("PRAGMA max_page_count").fetchone()[0], mod.MAX_PAGES)
            mod.write_sample(db, t - mod.KEEP_SECONDS * 1000 - 1, GOOD)
            mod.write_sample(db, t - 20000, MIXED)
            mod.write_sample(db, t - 15000, GOOD)
            mod.write_sample(db, t, GOOD, max_rows=3)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT min(ts_ms) FROM samples").fetchone()[0], t-20000)
            db.close()
            before = hashlib.sha256(path.read_bytes()).digest()
            report = mod.report(path, 1, now_ms=t)
            self.assertEqual(report["observed_cycles"], 3)
            self.assertEqual(report["observation_gaps_over_7_5s"], 1)
            self.assertEqual(report["checks"]["adguard_udp"]["unknown"], 1)
            self.assertEqual(report["checks"]["gateway"]["failed"], 1)
            self.assertEqual(report["recent_problem_cycles"][0]["failed"], ["gateway", "public_dns"])
            self.assertEqual(report["recent_problem_cycles"][0]["unknown"], ["adguard_udp"])
            self.assertEqual(report["latest_age_seconds"], 0)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)

    def test_row_cap_and_missing_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            with self.assertRaises(ValueError):
                mod.report(path, 1)
            self.assertFalse(path.exists())
            db = mod.open_writer(path)
            for i in range(5):
                mod.write_sample(db, i * 5000, GOOD, max_rows=3)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT min(ts_ms) FROM samples").fetchone()[0], 10000)
            db.close()
            with self.assertRaises(ValueError):
                mod.report(path, 25)

    def test_unrelated_database_is_not_repurposed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unrelated.sqlite3"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE unrelated (id INTEGER)")
            db.close()
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                mod.open_writer(path)
            self.assertEqual(path.read_bytes(), before)

    def test_unit_minimal_and_no_network_listener(self):
        unit = (ROOT / "scripts/network-health.service").read_text()
        for line in ("User=andris", "NoNewPrivileges=true", "CapabilityBoundingSet=",
                     "ProtectSystem=strict", "MemoryMax=96M", "StateDirectoryMode=0700",
                     "UMask=0077", "TasksMax=32"):
            self.assertIn(line, unit.splitlines())
        self.assertNotIn("docker", unit.lower())
        self.assertNotIn("grafana", unit.lower())

    def test_cli_invalid_binding_does_not_echo_or_create_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "binding.json"
            db = Path(tmp) / "sample.sqlite3"
            path.write_text('{"bad":"private-value"}')
            r = subprocess.run([sys.executable, "-B", str(SCRIPT), "run",
                                "--binding", str(path), "--database", str(db)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertNotIn("private-value", r.stderr + r.stdout)
            self.assertFalse(db.exists())


if __name__ == "__main__":
    unittest.main()
