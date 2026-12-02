#!/usr/bin/env python3
"""Synthetic only: no production endpoint, token, or service calls."""
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops/lib"))
import ha_admin_api as api

SOURCE = "a" * 40
SYNTHETIC = "synthetic-test-value"
CFG = {"alias": "Synthetic", "sequence": [{"stop": "test"}], "mode": "single"}


def response(id_, data):
    return {"type": "result", "id": id_, "success": True, "result": data}


class WS:
    def __init__(self, replies):
        self.replies, self.sent = iter(replies), []

    def send(self, raw):
        self.sent.append(json.loads(raw))

    def recv(self, timeout):
        return json.dumps(next(self.replies))


def auth(version=api.CORE, admin=True, owner=False):
    return [{"type": "auth_required", "ha_version": version}, {"type": "auth_ok", "ha_version": version}, response(1, {"is_admin": admin, "is_owner": owner, "name": "PRIVATE"})]


class FakeTransport:
    def __init__(self, replies, version=api.CORE):
        self.replies, self.calls, self.version = iter(replies), [], version

    def authenticate(self):
        return self.version

    def request(self, req):
        self.calls.append(req)
        result = next(self.replies)
        if isinstance(result, Exception):
            raise result
        return result


def run(op, replies, name="synthetic", version=api.CORE):
    fake = FakeTransport(replies, version)
    return api.execute(fake, name, op, SOURCE, api.plan(name, op, SOURCE)), fake


class Tests(unittest.TestCase):
    def test_auth_and_correlation(self):
        ws = WS(auth() + [response(2, [])])
        t = api.Transport(SYNTHETIC, ws)
        self.assertEqual(t.authenticate(), api.CORE)
        self.assertEqual(t.request(api.Request("WS", "config_entries/get", "{}")), [])
        self.assertEqual(ws.sent[0], {"type": "auth", "access_token": SYNTHETIC})
        self.assertEqual([x.get("id") for x in ws.sent[1:]], [1, 2])

    def test_non_admin_owner_and_bad_auth(self):
        for replies in (auth(admin=False), auth(owner=True), [{"type": "auth_ok", "ha_version": api.CORE}], auth()[:1] + [{"type": "auth_invalid", "message": SYNTHETIC}]):
            with self.assertRaises(api.Refused):
                api.Transport(SYNTHETIC, WS(replies)).authenticate()

    def test_invalid_reply(self):
        for reply in (response(3, []), response(True, []), {"id": 2, "type": "result", "success": False, "error": SYNTHETIC}, {"id": 2, "type": "event", "success": True}):
            t = api.Transport(SYNTHETIC, WS(auth() + [reply]))
            t.authenticate()
            with self.assertRaises(api.Refused):
                t.request(api.Request("WS", "config_entries/get", "{}"))

    def test_json_duplicate_nonfinite(self):
        for raw in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}'):
            with self.assertRaises(api.Refused):
                api.parse(raw)

    def test_registry_and_projection(self):
        ops = api.registry(CFG)
        self.assertEqual({name for name, op in ops.items() if op.risk == "LIVE"}, {"dry-run-once"})
        for name, op in ops.items():
            self.assertEqual(len(api.plan(name, op, SOURCE)), 64)
        result, fake = run(ops["dry-run-config-match"], [CFG], "dry-run-config-match")
        self.assertTrue(result["result"])
        self.assertEqual(len(fake.calls), 1)
        result, _ = run(ops["pump-state"], [{"state": "off", "attributes": {"private": SYNTHETIC}}])
        self.assertEqual(result["result"], "off")
        self.assertNotIn(SYNTHETIC, json.dumps(result))
        self.assertEqual(api.project([{"private": SYNTHETIC}], "count"), 1)
        with self.assertRaises(api.Refused):
            api.project({"state": SYNTHETIC}, "switch")

    def test_readonly_and_plan_binding(self):
        for req in (api.Request("POST", "/api/services/script/test", "{}"), api.Request("WS", "input_datetime/create", "{}")):
            with self.assertRaises(api.Refused):
                api.plan("bad", api.Operation(req, "ack"), SOURCE)
        op = api.registry(CFG)["pump-state"]
        fake = FakeTransport([])
        with self.assertRaises(api.Refused):
            api.execute(fake, "pump-state", op, SOURCE, "b" * 64)
        self.assertEqual(fake.calls, [])
        self.assertNotEqual(api.plan("pump-state", op, SOURCE), api.plan("pump-state", op, "b" * 40))

    def test_preview_preconditions_and_no_retry(self):
        op = api.registry(CFG)["dry-run-once"]
        off = {"state": "off"}
        payload = {"service_response": {"dry_run": True, "live_authorized": False, "candidate_seconds": 45, "decision": "block_frost", "dry": 0, "measured_moist": 9, "assumed_moist": [5], "invalid_sensors": [], "minimum_c": -2, "private": SYNTHETIC}}
        result, fake = run(op, [CFG, off, off, payload, CFG, off, off])
        self.assertEqual(result["result"]["decision"], "block_frost")
        self.assertNotIn(SYNTHETIC, json.dumps(result))
        self.assertEqual(fake.calls.count(op.request), 1)
        for before in ([{"sequence": [{"action": "switch.turn_on"}]}], [CFG, {"state": "on"}], [CFG, off, {"state": "on"}]):
            f = FakeTransport(before)
            with self.assertRaises(api.Refused):
                api.execute(f, "dry-run-once", op, SOURCE, api.plan("dry-run-once", op, SOURCE))
            self.assertNotIn(op.request, f.calls)
        with self.assertRaises(api.Refused):
            run(op, [], version="2026.11.1")
        for failed in (TimeoutError(), {"error": SYNTHETIC}, {"service_response": {"live_authorized": True}}):
            result, fake = run(op, [CFG, off, off, failed])
            self.assertEqual(result, {"status": "STOP_UNKNOWN_NO_RETRY"})
            self.assertEqual(fake.calls.count(op.request), 1)

    def test_reviewed_write_descriptor_shapes(self):
        # Illustrative synthetic config/service operations, not CLI registrations.
        check = api.Check(api.Request("GET", "/api/states/script.synthetic"), "switch", '"off"')
        for req in (api.Request("POST", "/api/config/script/config/synthetic", '{"sequence":[]}'), api.Request("POST", "/api/config/automation/config/synthetic", '{"initial_state":false}'), api.Request("WS", "input_datetime/update", '{"input_datetime_id":"synthetic","name":"Synthetic"}'), api.Request("WS", "config_entries/update", '{"entry_id":"synthetic","title":"Synthetic"}')):
            op = api.Operation(req, "ack", "LIVE", api.CORE, (check,), (check,))
            result, fake = run(op, [{"state": "off"}, {"result": "ok"}, {"state": "off"}])
            self.assertTrue(result["result"])
            self.assertEqual(fake.calls.count(req), 1)
        with self.assertRaises(api.Refused):
            api.plan("bad", api.Operation(req, "ack", "LIVE", api.CORE), SOURCE)

    def test_websocket_real_mock_and_redirect(self):
        from http import HTTPStatus
        from websockets.sync.server import serve
        from websockets.exceptions import InvalidStatus
        received = []
        def handler(ws):
            ws.send(json.dumps(auth()[0]))
            received.append(json.loads(ws.recv(timeout=2)))
            ws.send(json.dumps(auth()[1]))
            received.append(json.loads(ws.recv(timeout=2)))
            ws.send(json.dumps(auth()[2]))
        with serve(handler, "127.0.0.1", 0, compression=None) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with patch.object(api, "PORT", server.socket.getsockname()[1]):
                    with api.open_ws() as ws:
                        self.assertEqual(api.Transport(SYNTHETIC, ws).authenticate(), api.CORE)
                self.assertEqual(received, [{"type": "auth", "access_token": SYNTHETIC}, {"type": "auth/current_user", "id": 1}])
            finally:
                server.shutdown()
                worker.join(2)
        seen = []
        def redirect(conn, req):
            seen.append(req.path)
            reply = conn.respond(HTTPStatus.FOUND, "redirect")
            reply.headers["Location"] = "ws://127.0.0.1:1/leak"
            return reply
        with serve(lambda _: None, "127.0.0.1", 0, process_request=redirect) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with patch.object(api, "PORT", server.socket.getsockname()[1]):
                    with self.assertRaises(InvalidStatus):
                        api.open_ws()
                self.assertEqual(seen, ["/api/websocket"])
            finally:
                server.shutdown()
                worker.join(2)

    def test_rest_real_mock_server_redirect_and_identity(self):
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                if self.path == "/api/redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:1/leak")
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"message":"API running."}')
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(api, "PORT", server.server_port):
                t = api.Transport(SYNTHETIC, None)
                self.assertEqual(t.request(api.Request("GET", "/api/")), {"message": "API running."})
                with self.assertRaises(api.Refused):
                    t.request(api.Request("GET", "/api/redirect"))
                with self.assertRaises(api.Refused):
                    t.request(api.state(api.PUMP))
                with self.assertRaises(api.Refused):
                    t.request(api.Request("GET", "http://example.invalid/api/"))
            self.assertEqual([x[0] for x in seen], ["/api/", "/api/redirect", "/api/states/" + api.PUMP])
            self.assertTrue(all(x[1] == "Bearer " + SYNTHETIC for x in seen))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)


if __name__ == "__main__":
    unittest.main()
