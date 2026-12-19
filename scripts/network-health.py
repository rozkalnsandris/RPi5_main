#!/usr/bin/env python3
"""Local-only IPv4 network health sampler and read-only report."""
from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

CHECKS = ("gateway", "wan_cloudflare", "wan_google", "adguard_udp",
          "adguard_tcp", "public_dns")
CADENCE = 5
KEEP_SECONDS = 15 * 86400
MAX_ROWS = KEEP_SECONDS // CADENCE
PAGE_SIZE = 4096
MAX_PAGES = 16384
STATE = Path("/var/lib/network-health/health.sqlite3")
BINDING = Path("/etc/network-health/bindings.json")
PRIVATE = tuple(ipaddress.ip_network(x) for x in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
FIELDS = tuple(f"{name}_{suffix}" for name in CHECKS for suffix in ("ok", "ms"))


def unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def binding(raw):
    obj = json.loads(raw, object_pairs_hook=unique_pairs)
    if not isinstance(obj, dict) or set(obj) != {"gateway_ipv4", "adguard_ipv4"}:
        raise ValueError("invalid binding")
    for value in obj.values():
        if not isinstance(value, str) or not any(ipaddress.IPv4Address(value) in n for n in PRIVATE):
            raise ValueError("expected private IPv4")
    if obj["gateway_ipv4"] == obj["adguard_ipv4"]:
        raise ValueError("targets must differ")
    return obj


def read_binding(path):
    with path.open(encoding="utf-8") as handle:
        raw = handle.read(4097)
    if len(raw) > 4096:
        raise ValueError("binding too large")
    return binding(raw)


def commands(b):
    def ping(addr):
        return ["/usr/bin/ping", "-4", "-n", "-c", "1", "-W", "2", addr]

    def dns(addr, tcp=False):
        # Ignore ~/.digrc and prohibit UDP-to-TCP fallback. No client query data.
        return ["/usr/bin/dig", "-r", "-4", "@" + addr, "example.org.", "A",
                "+time=2", "+tries=1", "+noall", "+comments", "+answer",
                "+noedns", "+tcp" if tcp else "+notcp", "+ignore"]

    return (ping(b["gateway_ipv4"]), ping("1.1.1.1"), ping("8.8.8.8"),
            dns(b["adguard_ipv4"]), dns(b["adguard_ipv4"], True), dns("1.1.1.1"))


def dns_result(code, response):
    if code == 9:
        return 0  # dig: no reply
    if code != 0:
        return None  # local/tool error
    header = re.search(r"status:\s*([A-Z]+)", response)
    flags = re.search(r"^;; flags:\s*([^;]+);", response, re.M)
    if not header or not flags or "qr" not in flags.group(1).split():
        return None
    if header.group(1) != "NOERROR" or "tc" in flags.group(1).split():
        return 0
    for line in response.splitlines():
        # +answer is the only resource-record section requested.
        fields = line.split()
        if len(fields) == 5 and not line.startswith(";") and fields[2:4] == ["IN", "A"]:
            try:
                if int(ipaddress.IPv4Address(fields[4])) != 0:
                    return 1
            except ValueError:
                pass
    return 0


def probe(command):
    start = time.monotonic()
    try:
        # Fixed absolute executables and argument list, no shell or inherited config.
        completed = subprocess.run(command, capture_output=True, text=True,
                                   errors="replace", timeout=3,
                                   env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
        if command[0] == "/usr/bin/ping":
            ok = {0: 1, 1: 0}.get(completed.returncode)
        else:
            ok = dns_result(completed.returncode, completed.stdout)
        return ok, round((time.monotonic() - start) * 1000)
    except (OSError, subprocess.TimeoutExpired):
        return None, round((time.monotonic() - start) * 1000)


def sample(pool, b):
    # Independent parallel checks: one nonresponsive target cannot block other probes.
    return tuple(pool.map(probe, commands(b)))


def open_writer(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid database path")
    db = sqlite3.connect(path, timeout=2)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1) or (version == 0 and db.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]):
            raise ValueError("unexpected database schema")
        db.execute(f"PRAGMA page_size={PAGE_SIZE}")
        if db.execute("PRAGMA page_size").fetchone()[0] != PAGE_SIZE:
            raise ValueError("invalid page size")
        if db.execute(f"PRAGMA max_page_count={MAX_PAGES}").fetchone()[0] != MAX_PAGES:
            raise ValueError("database exceeds bound")
        if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise ValueError("unexpected journal mode")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA cache_size=-1024")
        if version == 0:
            # First install only; never repurpose an unrelated database.
            cols = ", ".join(f"{n}_ok INTEGER CHECK ({n}_ok IN (0, 1)), "
                             f"{n}_ms INTEGER NOT NULL CHECK ({n}_ms >= 0)" for n in CHECKS)
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(f"CREATE TABLE samples (id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, {cols})")
                db.execute("CREATE INDEX samples_time ON samples(ts_ms)")
                db.execute("PRAGMA user_version=1")
        return db
    except BaseException:
        db.close()
        raise


def write_sample(db, ts_ms, results, max_rows=MAX_ROWS):
    if len(results) != len(CHECKS):
        raise ValueError("incomplete sample")
    flat = tuple(value for pair in results for value in pair)
    marks = ",".join("?" for _ in range(1 + len(flat)))
    with db:
        cursor = db.execute(f"INSERT INTO samples(ts_ms,{','.join(FIELDS)}) VALUES({marks})",
                            (ts_ms, *flat))
        db.execute("DELETE FROM samples WHERE ts_ms < ?", (ts_ms - KEEP_SECONDS * 1000,))
        db.execute("DELETE FROM samples WHERE id <= ?", (cursor.lastrowid - max_rows,))


def run_collector(b, path):
    os.umask(0o077)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        deadline = time.monotonic()
        ts_ms = time.time_ns() // 1_000_000
        results = sample(pool, b)
        if any(ok is None for ok, _ in results):
            raise ValueError("probe executable or local permission unavailable")
        db = open_writer(path)
        try:
            # Record actual sample start times; skip missed slots rather than backfilling.
            while True:
                write_sample(db, ts_ms, results)
                deadline += CADENCE
                now = time.monotonic()
                if deadline <= now:
                    deadline += (int((now - deadline) // CADENCE) + 1) * CADENCE
                time.sleep(max(0, deadline - time.monotonic()))
                ts_ms = time.time_ns() // 1_000_000
                results = sample(pool, b)
        finally:
            db.close()


def report(path, hours, now_ms=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError("database absent")
    if not 1 <= hours <= 24:
        raise ValueError("bounded reporting window")
    now_ms = time.time_ns() // 1_000_000 if now_ms is None else now_ms
    start = now_ms - hours * 3600000
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("unexpected database version")
        where = " WHERE ts_ms BETWEEN ? AND ?"
        bounds = (start, now_ms)
        count, first, last = db.execute(
            "SELECT count(*),min(ts_ms),max(ts_ms) FROM samples" + where, bounds).fetchone()
        stats = {}
        for name in CHECKS:
            good, bad, unknown, max_ms = db.execute(
                f"SELECT count(CASE WHEN {name}_ok=1 THEN 1 END),"
                f"count(CASE WHEN {name}_ok=0 THEN 1 END),"
                f"count(CASE WHEN {name}_ok IS NULL THEN 1 END),max({name}_ms) FROM samples"
                + where, bounds).fetchone()
            stats[name] = dict(ok=good, failed=bad, unknown=unknown, max_elapsed_ms=max_ms)
        gap_count = db.execute(
            "SELECT count(*) FROM (SELECT ts_ms-lag(ts_ms) OVER (ORDER BY ts_ms,id) AS delta "
            "FROM samples" + where + ") WHERE delta > 7500", bounds).fetchone()[0]
        problem = " OR ".join(f"{n}_ok IS NULL OR {n}_ok=0" for n in CHECKS)
        recent = db.execute("SELECT ts_ms," + ",".join(f"{n}_ok" for n in CHECKS)
                            + " FROM samples" + where + " AND (" + problem + ")"
                            + " ORDER BY ts_ms DESC,id DESC LIMIT 100", bounds)
        return {"window_hours": hours, "observed_cycles": count,
                "first_sample_epoch_ms": first, "last_sample_epoch_ms": last,
                "latest_age_seconds": None if last is None else (now_ms-last)/1000,
                "observation_gaps_over_7_5s": gap_count, "checks": stats,
                "recent_problem_cycles": [
                    {"epoch_ms": row[0],
                     "failed": [n for n, ok in zip(CHECKS, row[1:]) if ok == 0],
                     "unknown": [n for n, ok in zip(CHECKS, row[1:]) if ok is None]}
                    for row in recent]}
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "check", "report"))
    parser.add_argument("--binding", type=Path, default=BINDING)
    parser.add_argument("--database", type=Path, default=STATE)
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()
    try:
        if args.command == "report":
            print(json.dumps(report(args.database, args.hours), indent=2))
        elif args.command == "check":
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                rows = sample(pool, read_binding(args.binding))
            print(json.dumps(dict(zip(CHECKS, (x[0] for x in rows)))))
            return 0 if all(x[0] is not None for x in rows) else 2
        else:
            run_collector(read_binding(args.binding), args.database)
    except (ValueError, OSError, sqlite3.Error):
        # Do not log addresses, raw command output, config, or database rows.
        print("STOP: network health local compatibility, binding or storage error", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
