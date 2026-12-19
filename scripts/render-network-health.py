#!/usr/bin/env python3
"""Render local-only Network Health integration artifacts; never apply them."""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys

VERSION = "v0.30.0"
JOB = "network-health"
EXPORTER = "network-health-blackbox:9115"
QUERY = "example.org."
FIELDS = {"gateway_ipv4", "adguard_ipv4", "monitoring_network",
          "image_digest", "datasource_uid"}
V6_FIELDS = {"gateway_ipv6", "adguard_ipv6"}
PRIVATE_V4 = tuple(ipaddress.ip_network(x) for x in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
ULA = ipaddress.ip_network("fc00::/7")


def binding(value):
    if not isinstance(value, dict) or not FIELDS <= value.keys() or value.keys() - FIELDS - V6_FIELDS:
        raise ValueError("invalid binding fields")
    if any(not isinstance(v, str) or not v for v in value.values()):
        raise ValueError("binding values must be nonempty strings")
    if value.keys() & V6_FIELDS and not V6_FIELDS <= value.keys():
        raise ValueError("IPv6 requires both explicitly verified ULA targets")
    for key in ("gateway_ipv4", "adguard_ipv4"):
        ip = ipaddress.IPv4Address(value[key])
        if not any(ip in prefix for prefix in PRIVATE_V4):
            raise ValueError("IPv4 target must be an RFC1918 address")
    if value["gateway_ipv4"] == value["adguard_ipv4"]:
        raise ValueError("gateway and AdGuard must be distinct")
    if V6_FIELDS <= value.keys():
        for key in V6_FIELDS:
            if "%" in value[key] or ipaddress.IPv6Address(value[key]) not in ULA:
                raise ValueError("IPv6 target must be stable ULA, not link-local")
        if ipaddress.IPv6Address(value["gateway_ipv6"]) == ipaddress.IPv6Address(value["adguard_ipv6"]):
            raise ValueError("IPv6 gateway and AdGuard must be distinct")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}", value["monitoring_network"]) or value["monitoring_network"] in {"host", "bridge", "none"}:
        raise ValueError("use a verified user-defined monitoring network")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value["image_digest"]):
        raise ValueError("explicit verified image digest required")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value["datasource_uid"]):
        raise ValueError("invalid Grafana datasource UID")
    return value


def module_configs():
    modules = {}
    for family in ("ip4", "ip6"):
        ip = {"preferred_ip_protocol": family, "ip_protocol_fallback": False}
        modules["icmp_" + family] = {"prober": "icmp", "timeout": "3s", "icmp": ip.copy()}
        for protocol in ("udp", "tcp"):
            modules[f"dns_{protocol}_{family}"] = {
                "prober": "dns", "timeout": "3s",
                "dns": {**ip, "transport_protocol": protocol, "query_name": QUERY,
                        "query_type": "A", "recursion_desired": True,
                        "valid_rcodes": ["NOERROR"], "validate_answer_rrs": {
                            "fail_if_none_matches_regexp": [r"\sIN\s+A\s+([0-9]{1,3}\.){3}[0-9]{1,3}$"],
                            "fail_if_matches_regexp": [r"\sIN\s+A\s+0\.0\.0\.0$"]}}
            }
    return {"modules": modules}


def probe_targets(b):
    def group(family, gateway, adguard, wan1, wan2):
        def dns_target(addr):
            return f"[{addr}]:53" if family == "ip6" else f"{addr}:53"
        return [
            ("gateway_" + family, "icmp_" + family, gateway),
            ("wan_cloudflare_" + family, "icmp_" + family, wan1),
            ("wan_google_" + family, "icmp_" + family, wan2),
            ("adguard_udp_" + family, "dns_udp_" + family, dns_target(adguard)),
            ("adguard_tcp_" + family, "dns_tcp_" + family, dns_target(adguard)),
            ("public_dns_" + family, "dns_udp_" + family, dns_target(wan1)),
        ]
    result = group("ip4", b["gateway_ipv4"], b["adguard_ipv4"], "1.1.1.1", "8.8.8.8")
    if V6_FIELDS <= b.keys():
        result += group("ip6", b["gateway_ipv6"], b["adguard_ipv6"],
                        "2606:4700:4700::1111", "2001:4860:4860::8888")
    return result


def scrape_config(b):
    return {"scrape_configs": [{
        "job_name": JOB, "scrape_interval": "5s", "scrape_timeout": "4s",
        "metrics_path": "/probe",
        "static_configs": [{"targets": [target], "labels": {"check": check, "check_module": module}}
                           for check, module, target in probe_targets(b)],
        "relabel_configs": [
            {"source_labels": ["__address__"], "target_label": "__param_target"},
            {"source_labels": ["check_module"], "target_label": "__param_module"},
            {"source_labels": ["check"], "target_label": "instance"},
            {"target_label": "__address__", "replacement": EXPORTER},
            {"action": "labeldrop", "regex": "check_module"}],
        "metric_relabel_configs": [
            {"source_labels": ["__name__"], "action": "keep",
             "regex": "probe_success|probe_duration_seconds"}]}]}


def compose_config(b):
    return {
        "services": {"network-health-blackbox": {
            "image": f"prom/blackbox-exporter:{VERSION}@{b['image_digest']}",
            "user": "65534:65534", "command": ["--config.file=/config/blackbox.yml",
                                               "--web.listen-address=:9115"],
            "volumes": ["./blackbox.json:/config/blackbox.yml:ro"],
            "networks": ["monitoring"], "read_only": True, "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "sysctls": {"net.ipv4.ping_group_range": "65534 65534"},
            "mem_limit": "64m", "pids_limit": 64, "cpus": 0.25,
            "restart": "unless-stopped"}},
        "networks": {"monitoring": {"external": True, "name": b["monitoring_network"]}}}


def dashboard(b):
    datasource = {"type": "prometheus", "uid": b["datasource_uid"]}
    def target(expr, legend, ref="A"):
        return {"expr": expr, "legendFormat": legend, "refId": ref,
                "interval": "5s", "range": True}
    selector = 'job="network-health"'
    def fresh(metric):
        series = metric + "{" + selector + "}"
        # Prometheus lookback may return an old sample during a TSDB gap.
        # At most two nominal scrape intervals can represent current data.
        return "(" + series + " and (time() - timestamp(" + series + ") <= 10))"
    up = fresh("up")
    probe = fresh("probe_success") + " and on(job,check) (" + up + " == 1)"
    def panel(pid, title, kind, y, h, targets, unit="short", x=0, w=24):
        p = {"id": pid, "title": title, "type": kind, "datasource": datasource,
             "gridPos": {"x": x, "y": y, "w": w, "h": h}, "targets": targets,
             "interval": "5s", "maxDataPoints": 2500,
             "fieldConfig": {"defaults": {"unit": unit}, "overrides": []}, "options": {}}
        if kind == "state-timeline":
            p["fieldConfig"]["defaults"].update({
                "color": {"mode": "thresholds"},
                "thresholds": {"mode": "absolute", "steps": [
                    {"color": "red", "value": None}, {"color": "green", "value": 1}]},
                "mappings": [{"type": "value", "options": {
                    "0": {"text": "Failed", "color": "red"},
                    "1": {"text": "OK", "color": "green"}}}],
                "custom": {"spanNulls": False}})
            p["options"] = {"mergeValues": True, "showValue": "never"}
        else:
            p["fieldConfig"]["defaults"]["custom"] = {"spanNulls": False}
        return p
    return {"uid": "rpi5-network-health-v1", "title": "Network Health",
            "tags": ["network-health"], "schemaVersion": 39, "version": 1,
            "timezone": "browser", "refresh": "10s",
            "time": {"from": "now-30m", "to": "now"},
            "panels": [
                panel(1, "Probe availability (missing = unknown)", "state-timeline", 0, 9,
                      [target(probe, "{{check}}")]),
                panel(2, "Scrape availability", "state-timeline", 9, 8,
                      [target(up, "{{check}}")]),
                panel(3, "Probe duration", "timeseries", 17, 8,
                      [target("(" + fresh("probe_duration_seconds") + " and on(job,check) (" + up + " == 1))*1000", "{{check}}")], "ms"),
                panel(4, "Available host RAM (where collected)", "timeseries", 25, 7,
                      [target("node_memory_MemAvailable_bytes / 1048576", "Available RAM")], "mbytes", 0, 12),
                panel(5, "Wired carrier drops (5m, where collected)", "timeseries", 25, 7,
                      [target('increase(node_network_carrier_down_changes_total{device="eth0"}[5m])', "Ethernet drops")], "short", 12, 12)]}


def render(component, raw):
    b = binding(raw)
    builders = {"blackbox": lambda _: module_configs(), "scrape": scrape_config,
                "compose": compose_config, "dashboard": dashboard}
    return builders[component](b)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate binding key")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=("blackbox", "scrape", "compose", "dashboard"))
    args = parser.parse_args()
    try:
        # Private bindings only from stdin; don't echo invalid values.
        raw = sys.stdin.read(8193)
        if len(raw) > 8192:
            raise ValueError("binding exceeds maximum size")
        result = render(args.component, json.loads(raw, object_pairs_hook=unique_pairs))
    except (ValueError, TypeError, KeyError):
        print("STOP: invalid or incomplete private network-health binding", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
