"""One-shot, source-reviewed HA API client. No credential discovery or daemon."""
import argparse
import hashlib
import http.client
import json
import logging
import math
import os
import re
import signal
import stat
from dataclasses import asdict, dataclass
from pathlib import Path

HOST, PORT = "127.0.0.1", 8123
CORE = "2026.11.0"  # Version-specific commands reviewed against this Core tag.
LIMIT = 1024 * 1024
TIMEOUT = 8
PUMP = "switch.balkona_laistisana_suknis"
SCRIPT = "script.balkons_watering_dry_run"
MARKER = "input_datetime.balkons_last_watering_attempt"
SCRIPT_PATH = "/api/config/script/config/balkons_watering_dry_run"


class Refused(Exception):
    pass


def require(ok):
    if not ok:
        raise Refused()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def parse(raw):
    require(isinstance(raw, (str, bytes)) and len(raw) <= LIMIT)
    def pairs(items):
        result = dict(items)
        require(len(result) == len(items))
        return result
    def invalid(_):
        raise Refused()
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


@dataclass(frozen=True)
class Request:
    method: str
    endpoint: str
    body: str = "null"  # Canonical JSON, immutable, reviewed in source.


@dataclass(frozen=True)
class Check:
    request: Request
    projection: str
    expected: str


@dataclass(frozen=True)
class Operation:
    request: Request
    projection: str
    risk: str = "READ"
    version: str = ""
    before: tuple = ()
    after: tuple = ()


def state(entity):
    return Request("GET", "/api/states/" + entity)


def registry(cfg=None):
    if cfg is None:
        import yaml
        root = Path(__file__).resolve().parents[2]
        cfg = yaml.safe_load((root / "ops/homeassistant/balkons-watering-dry-run.yaml").read_text(encoding="utf-8"))["balkons_watering_dry_run"]
    match = Check(Request("GET", SCRIPT_PATH), "identity", canonical(cfg))
    off = Check(state(PUMP), "switch", canonical("off"))
    idle = Check(state(SCRIPT), "switch", canonical("off"))
    return {
        "probe": Operation(Request("GET", "/api/"), "health"),
        "pump-state": Operation(state(PUMP), "switch"),
        "dry-run-state": Operation(state(SCRIPT), "switch"),
        "attempt-marker": Operation(state(MARKER), "date"),
        "telegram-notification-state": Operation(state("automation.balkons_telegram_native_notification_staged"), "switch"),
        "telegram-commands-state": Operation(state("automation.balkons_telegram_polling_commands_staged"), "switch"),
        "mqtt-entries": Operation(Request("WS", "config_entries/get", canonical({"domain": "mqtt"})), "count", version=CORE),
        "date-helpers": Operation(Request("WS", "input_datetime/list", "{}"), "count", version=CORE),
        "dry-run-config-match": Operation(match.request, "match", version=CORE, before=(match,)),
        "dry-run-once": Operation(Request("POST", "/api/services/script/balkons_watering_dry_run?return_response", "{}"), "preview", "LIVE", CORE, (match, off, idle), (match, off, idle)),
    }


def plan(name, op, source):
    require(re.fullmatch(r"[0-9a-f]{40}", source) is not None)
    def readonly(req):
        return req.method == "GET" or (req.method == "WS" and req.endpoint in ("config_entries/get", "input_datetime/list"))
    require(op.risk in ("READ", "LIVE"))
    require(op.request.method in ("GET", "POST", "DELETE", "WS"))
    require(op.risk == "LIVE" or readonly(op.request))
    require(all(readonly(item.request) for item in op.before + op.after))
    require(op.risk != "LIVE" or (op.version and op.before and op.after and not readonly(op.request)))
    require(op.projection != "identity" and (op.projection != "match" or (op.risk == "READ" and len(op.before) == 1 and op.before[0].request == op.request and op.before[0].projection == "identity")))
    data = canonical({"source": source, "name": name, "operation": asdict(op)})
    return hashlib.sha256(data.encode()).hexdigest()


def project(value, kind):
    if kind == "identity":  # Internal exact comparison only; never stdout.
        return value
    if kind == "count":
        require(isinstance(value, list) and all(isinstance(item, dict) for item in value))
        return len(value)
    require(isinstance(value, dict))
    if kind == "health":
        require(value.get("message") == "API running.")
        return True
    if kind == "switch":
        require(value.get("state") in ("on", "off", "unknown", "unavailable"))
        return value["state"]
    if kind == "date":
        from datetime import date
        attrs = value.get("attributes")
        require(isinstance(attrs, dict) and attrs.get("has_date") is True and attrs.get("has_time") is False)
        day = value.get("state")
        require(isinstance(day, str) and date.fromisoformat(day).isoformat() == day)
        return day
    if kind == "ack":
        require(value.get("result") == "ok")
        return True
    if kind == "preview":
        result = value.get("service_response")
        require(isinstance(result, dict) and result.get("dry_run") is True and result.get("live_authorized") is False)
        require(result.get("decision") in ("would_water", "block_timezone", "block_pump_state", "block_day_state", "block_already_attempted", "block_sensor_value", "block_sensor_coverage", "block_forecast", "block_frost", "skip_dry_quorum", "skip_moist"))
        require(result.get("candidate_seconds") == 45)
        out = {"decision": result["decision"], "dry_run": True, "live_authorized": False}
        for field in ("dry", "measured_moist"):
            require(type(result.get(field)) is int and 0 <= result[field] <= 10)
            out[field] = result[field]
        for field in ("assumed_moist", "invalid_sensors"):
            ids = result.get(field)
            require(isinstance(ids, list) and all(type(i) is int and i in (1,3,4,5,6,7,8,9,10,12) for i in ids) and len(ids) == len(set(ids)))
            out[field] = ids
        require(out["dry"] + out["measured_moist"] + len(out["assumed_moist"]) + len(out["invalid_sensors"]) == 10 and not set(out["assumed_moist"]) & set(out["invalid_sensors"]))
        low = result.get("minimum_c")
        require(low is None or (type(low) in (int, float) and math.isfinite(low) and -100 <= low <= 100))
        out["minimum_c"] = low
        return out
    raise Refused()


class Transport:
    def __init__(self, token, ws):
        self.token, self.ws, self.seq = token, ws, 0
        self.dispatched = False

    def recv(self):
        message = parse(self.ws.recv(timeout=TIMEOUT))
        require(isinstance(message, dict))
        return message

    def authenticate(self):
        hello = self.recv()
        require(hello.get("type") == "auth_required")
        version = hello.get("ha_version")
        require(isinstance(version, str) and re.fullmatch(r"20[0-9]{2}\.[0-9]{1,2}\.[0-9]{1,3}", version))
        self.ws.send(canonical({"type": "auth", "access_token": self.token}))
        reply = self.recv()
        require(reply.get("type") == "auth_ok" and reply.get("ha_version") == version)
        user = self.request(Request("WS", "auth/current_user", "{}"))
        require(isinstance(user, dict) and user.get("is_admin") is True and user.get("is_owner") is False)
        return version

    def request(self, req):
        payload = parse(req.body)
        if req.method == "WS":
            require(re.fullmatch(r"[a-z_]+(?:/[a-z_]+)*", req.endpoint) and isinstance(payload, dict) and not ({"id", "type", "access_token"} & payload.keys()))
            require(not req.endpoint.startswith(("auth/", "config/auth/")) or req.endpoint == "auth/current_user")
            self.seq += 1
            self.ws.send(canonical({"id": self.seq, "type": req.endpoint, **payload}))
            reply = self.recv()
            require(reply.get("type") == "result" and type(reply.get("id")) is int and reply["id"] == self.seq and reply.get("success") is True and "result" in reply)
            return reply["result"]
        require(req.method in ("GET", "POST", "DELETE") and re.fullmatch(r"/api/(?:[a-zA-Z0-9_.-]+/)*[a-zA-Z0-9_.-]*(?:\?return_response)?", req.endpoint))
        require(not any(part in (".", "..") for part in req.endpoint.split("/")))
        conn = http.client.HTTPConnection(HOST, PORT, timeout=TIMEOUT)
        try:
            body = None if payload is None else req.body.encode()
            conn.request(req.method, req.endpoint, body=body, headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json", "Accept": "application/json"})
            response = conn.getresponse()
            require(response.status in (200, 201))  # No redirects or replay.
            result = parse(response.read(LIMIT + 1))
            if req.endpoint.startswith("/api/states/"):
                require(isinstance(result, dict) and result.get("entity_id") == req.endpoint.removeprefix("/api/states/"))
            return result
        finally:
            conn.close()


def execute(transport, name, op, source, expected):
    require(plan(name, op, source) == expected)
    version = transport.authenticate()
    require(not op.version or version == op.version)
    def check(items):
        for item in items:
            value = project(transport.request(item.request), item.projection)
            require(canonical(value) == item.expected)
    check(op.before)
    # Config-match returns a boolean only, not the compared YAML.
    if op.projection == "match":
        return {"version": version, "result": True}
    try:
        if op.risk == "LIVE":
            transport.dispatched = True
        result = project(transport.request(op.request), op.projection)
        check(op.after)
    except Exception:
        if op.risk == "LIVE":
            return {"status": "STOP_UNKNOWN_NO_RETRY"}
        raise
    return {"version": version, "result": result}


def inherited_token():
    # Reserved for a separately approved trusted launcher, not a CLI secret path.
    require(stat.S_ISFIFO(os.fstat(3).st_mode))
    with os.fdopen(3, "rb") as stream:
        token = stream.read(4098).decode("ascii")
    require(re.fullmatch(r"[A-Za-z0-9._~-]{1,4096}\n?", token))
    return token.rstrip("\n")


def open_ws():
    from websockets.sync.client import connect
    return connect(f"ws://{HOST}:{PORT}/api/websocket", proxy=None, compression=None, open_timeout=TIMEOUT, close_timeout=1, max_size=LIMIT, ping_interval=None)


def main():
    logging.disable(logging.CRITICAL)
    try:
        ops = registry()
    except Exception:
        print(canonical({"status": "BLOCKED"}))
        return 1
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=sorted(ops))
    parser.add_argument("--source", required=True)
    parser.add_argument("--expected-plan")  # Absent => offline description only.
    args = parser.parse_args()
    op = ops[args.operation]
    try:
        digest = plan(args.operation, op, args.source)
    except Exception:
        print(canonical({"status": "BLOCKED"}))
        return 1
    if args.expected_plan is None:
        print(canonical({"operation": args.operation, "risk": op.risk, "source": args.source, "method": op.request.method, "endpoint": op.request.endpoint, "reviewed_version": op.version or None, "plan_sha256": digest}))
        return 0
    transport = None
    try:
        require(args.expected_plan == digest)
        def deadline(*_):
            raise TimeoutError()
        signal.signal(signal.SIGALRM, deadline)
        signal.alarm(40)
        token = inherited_token()
        with open_ws() as ws:
            transport = Transport(token, ws)
            result = execute(transport, args.operation, op, args.source, digest)
        print(canonical(result))
        return 1 if "status" in result else 0
    except Exception:
        print(canonical({"status": "STOP_UNKNOWN_NO_RETRY" if transport is not None and transport.dispatched else "BLOCKED"}))
        return 1
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    raise SystemExit(main())
