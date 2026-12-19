#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/render-network-health.py"
spec = importlib.util.spec_from_file_location("network_health", SCRIPT)
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)

BASE = {"gateway_ipv4": "10.77.0.1", "adguard_ipv4": "10.77.0.2",
        "monitoring_network": "synthetic-monitoring",
        "image_digest": "sha256:" + "a" * 64, "datasource_uid": "synthetic"}


class NetworkHealthTest(unittest.TestCase):
    def test_six_independent_ipv4_probes(self):
        cfg = mod.render("scrape", BASE)["scrape_configs"][0]
        self.assertEqual(cfg["scrape_interval"], "5s")
        self.assertEqual(cfg["scrape_timeout"], "4s")
        self.assertEqual(cfg["metrics_path"], "/probe")
        rows = cfg["static_configs"]
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({row["labels"]["check"] for row in rows}), 6)
        self.assertEqual(rows[1]["targets"], ["1.1.1.1"])
        self.assertEqual(rows[2]["targets"], ["8.8.8.8"])
        self.assertEqual(rows[3]["targets"], [BASE["adguard_ipv4"] + ":53"])
        self.assertEqual(rows[4]["labels"]["check_module"], "dns_tcp_ip4")
        self.assertEqual(rows[5]["targets"], ["1.1.1.1:53"])
        self.assertIn({"source_labels": ["check"], "target_label": "instance"}, cfg["relabel_configs"])

    def test_dns_validates_and_never_ip_fallback(self):
        modules = mod.render("blackbox", BASE)["modules"]
        for name, cfg in modules.items():
            self.assertEqual(cfg["timeout"], "3s")
            p = cfg[cfg["prober"]]
            self.assertFalse(p["ip_protocol_fallback"])
            self.assertEqual(p["preferred_ip_protocol"], name[-3:])
            if cfg["prober"] == "dns":
                self.assertEqual(p["query_name"], "example.org.")
                self.assertEqual(p["query_type"], "A")
                self.assertEqual(p["valid_rcodes"], ["NOERROR"])
                self.assertTrue(p["validate_answer_rrs"]["fail_if_none_matches_regexp"])

    def test_ipv6_opt_in_and_explicit_family(self):
        b = {**BASE, "gateway_ipv6": "fd42::1", "adguard_ipv6": "fd42::2"}
        rows = mod.render("scrape", b)["scrape_configs"][0]["static_configs"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[9]["targets"], ["[fd42::2]:53"])
        self.assertEqual(rows[10]["labels"]["check_module"], "dns_tcp_ip6")
        self.assertEqual(rows[11]["targets"], ["[2606:4700:4700::1111]:53"])

    def test_reject_unsafe_or_incomplete_binding(self):
        for changes in ({"gateway_ipv4": "127.0.0.1"}, {"gateway_ipv4": "8.8.8.8"},
                        {"adguard_ipv4": BASE["gateway_ipv4"]},
                        {"monitoring_network": "host"}, {"monitoring_network": "../x"},
                        {"image_digest": "latest"}, {"datasource_uid": "bad/uid"},
                        {"gateway_ipv6": "fd42::1"},
                        {"gateway_ipv6": "fe80::1", "adguard_ipv6": "fd42::2"},
                        {"gateway_ipv6": "fd42::1%eth0", "adguard_ipv6": "fd42::2"},
                        {"extra": "should-not-be-emitted"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    mod.render("compose", {**BASE, **changes})

    def test_compose_least_privilege(self):
        c = mod.render("compose", BASE)
        s = c["services"]["network-health-blackbox"]
        self.assertNotIn("ports", s)
        self.assertNotIn("privileged", s)
        self.assertNotIn("cap_add", s)
        self.assertEqual(s["cap_drop"], ["ALL"])
        self.assertTrue(s["read_only"])
        self.assertEqual(s["user"], "65534:65534")
        self.assertEqual(s["sysctls"], {"net.ipv4.ping_group_range": "65534 65534"})
        self.assertEqual(s["image"], "prom/blackbox-exporter:v0.30.0@" + BASE["image_digest"])
        self.assertEqual(s["volumes"], ["./blackbox.json:/config/blackbox.yml:ro"])
        self.assertEqual(s["mem_limit"], "64m")
        self.assertEqual(c["networks"]["monitoring"]["external"], True)

    def test_dashboard_distinguishes_no_scrape_from_probe_failure(self):
        d = mod.render("dashboard", BASE)
        self.assertEqual(d["time"]["from"], "now-30m")
        expr = d["panels"][0]["targets"][0]["expr"]
        self.assertIn('up{job="network-health"}', expr)
        self.assertIn('timestamp(probe_success{job="network-health"}) <= 10', expr)
        self.assertIn('timestamp(up{job="network-health"}) <= 10', expr)
        self.assertIn("== 1", expr)
        self.assertNotIn("or vector(0)", expr)
        self.assertIn('timestamp(up{job="network-health"}) <= 10', d["panels"][1]["targets"][0]["expr"])
        self.assertIn('timestamp(probe_duration_seconds{job="network-health"}) <= 10', d["panels"][2]["targets"][0]["expr"])
        for p in d["panels"]:
            self.assertEqual(p["datasource"]["uid"], BASE["datasource_uid"])
            self.assertFalse(p["fieldConfig"]["defaults"]["custom"]["spanNulls"])

    def test_cli_fails_closed_without_echo(self):
        bad = subprocess.run([sys.executable, str(SCRIPT), "scrape"],
                             input=json.dumps({**BASE, "unexpected": "private-value"}),
                             text=True, capture_output=True, check=False)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stdout, "")
        self.assertNotIn("private-value", bad.stderr)
        duplicate = subprocess.run([sys.executable, str(SCRIPT), "scrape"],
                                   input='{"gateway_ipv4":"10.77.0.1","gateway_ipv4":"10.77.0.2"}',
                                   text=True, capture_output=True, check=False)
        self.assertEqual(duplicate.returncode, 2)
        self.assertEqual(duplicate.stdout, "")
        good = subprocess.run([sys.executable, str(SCRIPT), "dashboard"],
                              input=json.dumps(BASE), text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(good.stdout)["title"], "Network Health")


if __name__ == "__main__":
    unittest.main()
