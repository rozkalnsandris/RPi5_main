#!/usr/bin/env python3
"""Synthetic final-response collector regression; no production paths or tokens."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "origin", ROOT / "scripts/ausmalwiese_goatcounter_origin_v1.py")
origin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(origin)
EVENT = {"host": "ausmalwiese.de", "method": "GET", "path": "/detail.html",
         "page_id": "0123456", "status": 200, "html": True, "completed": True,
         "eligible": True, "source": "google", "country": "DE"}
CATALOG = [{"id": "0123456", "preview": "a.webp", "print": "a.png"},
           {"id": "1234567", "hidden": True, "preview": "b", "print": "b"}]
IDS = origin.visible_ids(CATALOG)
EXPECTED = {"no_sessions": True, "hits": [
    {"path": "/origin-request/ausmalbild/0123456", "ref": "Google", "location": "DE"}]}


def wire(event=EVENT, body=None):
    if body is None:
        body = json.dumps(event, separators=(",", ":")).encode("ascii")
    return (b"POST " + origin.FINAL_ROUTE + b" HTTP/1.0\r\nHost: origin-counter.invalid\r\n"
            b"Content-Type: application/json\r\nContent-Length: " + str(len(body)).encode()
            + b"\r\nConnection: close\r\n\r\n" + body)


class ContractTests(unittest.TestCase):
    def test_exact_payload_and_missing_dimensions(self):
        self.assertEqual(json.loads(origin.final_payload(EVENT, IDS)), EXPECTED)
        self.assertEqual(json.loads(origin.final_payload(dict(EVENT, source="", country=""), IDS)),
                         {"no_sessions": True, "hits": [{"path": "/origin-request/ausmalbild/0123456"}]})

    def test_reject_incomplete_non_200_or_untrusted_metadata(self):
        for change in ({"status": 304}, {"status": 403}, {"status": 308}, {"status": 500},
                       {"status": 200.0}, {"status": "200"}, {"completed": False}, {"completed": 1},
                       {"eligible": False}, {"html": False}, {"method": "HEAD"}, {"method": "POST"},
                       {"host": "preview.ausmalwiese.de"}, {"path": "/print.html"},
                       {"path": "/stats.html"}, {"path": "/health"}, {"path": "/media/x"},
                       {"path": "/detail.html?id=0123456"}, {"page_id": "1234567"},
                       {"page_id": "9999999"}, {"page_id": "0123456&x=secret"},
                       {"path": "/", "page_id": "0123456"}, {"source": "https://example.test/a"},
                       {"country": "DE-BE"}, {"source": []}, {"ip": "synthetic"},
                       {"user_agent": "synthetic"}, {"cookie": "synthetic"}, {"query": "synthetic"}):
            with self.subTest(change=change), self.assertRaises(origin.Stop):
                origin.final_payload(dict(EVENT, **change), IDS)
        for key in EVENT:
            with self.assertRaises(origin.Stop):
                origin.final_payload({k: v for k, v in EVENT.items() if k != key}, IDS)

    def test_parity_with_pinned_application_contract(self):
        fixture = os.environ.get("FINAL_RESPONSE_FIXTURE")
        if not fixture:
            self.skipTest("Immutable application fixture supplied by dedicated CI")
        sys.path.insert(0, str(Path(fixture) / "tools"))
        import goatcounter_server_count as app
        self.assertEqual(origin.FINAL_ROUTES, app.ROUTES)
        self.assertEqual(origin.FINAL_SOURCES, app.SOURCES)
        self.assertEqual(origin.FINAL_COUNTRIES, app.COUNTRIES)
        self.assertEqual(origin.FINAL_HOSTS, app.HOSTS)
        for path in (*app.ROUTES, "/detail.html"):
            for source, country in (("", ""), ("google", "DE"), ("instagram-reel", "US")):
                page_id = "0123456" if path == "/detail.html" else ""
                event = dict(EVENT, path=path, page_id=page_id, source=source, country=country)
                req = app.OriginRequest(EVENT["host"], "GET", path, 200, "text/html", True,
                                        "id=" + page_id if page_id else "", source, country)
                self.assertEqual(origin.final_payload(event, IDS), app.count_body(req, CATALOG))

    def test_transport_bound_to_distinct_candidate_site(self):
        body = origin.final_payload(EVENT, IDS)
        with mock.patch.object(origin, "_send_body_once") as sender:
            origin.send_final_once(body, b"synthetic-count-fixture")
            sender.assert_called_once_with(body, b"synthetic-count-fixture",
                                           b"goatcounter-origin.ausmalwiese.invalid")
        self.assertNotEqual(origin.FINAL_BACKEND_HOST, b"goatcounter.ausmalwiese.invalid")


class UnixTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="origin-final-test-")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.sock"
        self.catalog_path = Path(self.temp.name) / "catalog.json"
        self.catalog_path.write_text(json.dumps(CATALOG))
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(str(self.path))
        self.listener.listen(8)
        self.addCleanup(self.listener.close)
        self.sent = mock.Mock()
        self.collector = origin.FinalResponseCollector(
            self.listener, (os.getuid(), os.getgid()), origin.Catalog(self.catalog_path), self.sent)
        self.thread = threading.Thread(target=self.collector.serve)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.collector.stop.set()
        self.thread.join(timeout=1)

    def request(self, data=None):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(1)
            conn.connect(str(self.path))
            try:
                conn.sendall(wire() if data is None else data)
                conn.shutdown(socket.SHUT_WR)
                return conn.recv(1024)
            except (ConnectionResetError, BrokenPipeError):
                return b""

    def test_default_and_partial_gates_disabled(self):
        self.assertFalse(self.request())
        for release, site in ((True, False), (False, True), (1, True)):
            candidate = origin.FinalResponseCollector(None, None, None, self.sent,
                legal_release=release, aggregate_site_verified=site)
            with self.assertRaises(origin.Stop):
                candidate.process(None)
        self.sent.assert_not_called()

    def test_one_attempt_and_peer_filter(self):
        # Enable only this temporary fixture, not the source/runtime CLI.
        self.collector.enabled = True
        self.collector.peer = (os.getuid() + 1, os.getgid())
        self.assertFalse(self.request())
        self.sent.assert_not_called()
        self.collector.peer = (os.getuid(), os.getgid())
        self.assertTrue(self.request().startswith(b"HTTP/1.0 202"))
        self.sent.assert_called_once_with(origin.final_payload(EVENT, IDS))
        self.sent.side_effect = OSError("synthetic delivery ambiguity")
        self.assertFalse(self.request())
        self.assertEqual(self.sent.call_count, 2)

    def test_wire_rejects_legacy_raw_duplicate_and_invalid_frames(self):
        self.collector.enabled = True
        data = wire()
        for invalid in (data.replace(origin.FINAL_ROUTE, b"/internal/origin-count"),
                        data.replace(b"Host:", b"Cookie: synthetic\r\nHost:"),
                        data.replace(b"Host:", b"Host: origin-counter.invalid\r\nHost:"),
                        data.replace(b"Content-Type: application/json", b"Transfer-Encoding: chunked"),
                        data[:-1], data + data, wire(body=b"x" * 513),
                        wire(body=b'{"host":"a","host":"b"}'), wire(dict(EVENT, status=304)),
                        wire(dict(EVENT, completed=False))):
            self.assertFalse(self.request(invalid))
        self.sent.assert_not_called()
        self.catalog_path.write_text("[]")
        self.assertFalse(self.request())
        self.sent.assert_not_called()


class DatagramTests(unittest.TestCase):
    PREFIX = b"<182>Dec  5 21:00:00 aw_origin: "

    def setUp(self):
        if os.getuid() == 0 or os.getgid() == 0:
            self.skipTest("Datagram peer must be non-root")
        self.rx, self.tx = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(self.rx.close)
        self.addCleanup(self.tx.close)
        self.rx.settimeout(1)
        self.sender = mock.Mock()
        self.catalog = mock.Mock()
        self.catalog.get.return_value = IDS
        self.collector = origin.FinalDatagramCollector(
            self.rx, (os.getuid(), os.getgid()), self.catalog, self.sender)

    def frame(self, event=EVENT):
        return self.PREFIX + json.dumps(event).encode("ascii")

    def receive(self, data=None):
        self.tx.send(self.frame() if data is None else data)
        return self.collector.receive_once()

    def test_disabled_and_partial_gates(self):
        self.assertEqual(self.receive(), "DROPPED")
        for release, site in ((True, False), (False, True), (1, True)):
            self.collector = origin.FinalDatagramCollector(
                self.rx, (os.getuid(), os.getgid()), self.catalog, self.sender,
                legal_release=release, aggregate_site_verified=site)
            self.assertEqual(self.receive(), "DROPPED")
        self.sender.assert_not_called()
        self.catalog.get.assert_not_called()

    def test_actual_kernel_peer_and_exact_payload(self):
        self.collector.enabled = True
        self.assertEqual(self.receive(), "ACCEPTED")
        self.sender.assert_called_once_with(origin.final_payload(EVENT, IDS))
        self.assertEqual(json.loads(self.sender.call_args.args[0]), EXPECTED)

    def test_wrong_uid_or_gid_drops_before_catalog(self):
        self.collector.enabled = True
        for peer in ((os.getuid() + 1, os.getgid()), (os.getuid(), os.getgid() + 1)):
            self.collector.peer = peer
            self.assertEqual(self.receive(), "DROPPED")
        self.sender.assert_not_called()
        self.catalog.get.assert_not_called()

    def test_frames_and_current_catalog(self):
        self.collector.enabled = True
        for frame in (self.frame() + b"x" * 512, b"raw logs", wire(),
                      self.PREFIX + b'{"host":"a","host":"b"}',
                      self.frame(dict(EVENT, status=304)), self.frame(dict(EVENT, completed=False)),
                      self.frame(dict(EVENT, ip="synthetic")), self.frame(dict(EVENT, page_id="9999999"))):
            self.assertEqual(self.receive(frame), "DROPPED")
        self.catalog.get.return_value = frozenset()
        self.assertEqual(self.receive(), "DROPPED")
        self.sender.assert_not_called()

    def test_uncertain_delivery_no_retry(self):
        self.collector.enabled = True
        self.sender.side_effect = OSError("synthetic")
        self.assertEqual(self.receive(), "DELIVERY_UNKNOWN")
        self.sender.assert_called_once()

    def test_unexpected_descriptor_is_rejected(self):
        self.collector.enabled = True
        with open(os.devnull, "rb") as handle:
            self.tx.sendmsg([self.frame()], [(socket.SOL_SOCKET, socket.SCM_RIGHTS,
                                             struct.pack("i", handle.fileno()))])
            self.assertEqual(self.collector.receive_once(), "DROPPED")
        self.sender.assert_not_called()


if __name__ == "__main__":
    unittest.main()
