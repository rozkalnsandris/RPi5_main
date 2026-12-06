#!/usr/bin/env python3
"""Offline startup and source-unit tests; no production files or services."""
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ausmalwiese_goatcounter_origin_final_runtime_v1 as final

origin = final.origin
RECEIPT = {**dict.fromkeys(final.GATES, True),
           "schema": "ausmalwiese.origin-final-release.v1",
           "site": "goatcounter-origin.ausmalwiese.invalid",
           "collect_nothing": 1, "retention_days": 365,
           "peer": {"schema": "ausmalwiese.origin-peer.v1", "uid": 101, "gid": 101},
           "application_sha": "a" * 40, "evidence_sha256": "b" * 64}


def encode(obj):
    return json.dumps(obj).encode("ascii")


class StartupTests(unittest.TestCase):
    def test_strict_release_receipt(self):
        self.assertEqual(final.parse_release(encode(RECEIPT)), (101, 101))
        for key in final.GATES:
            for value in (False, 1, "true", None):
                with self.subTest(key=key, value=value), self.assertRaises(origin.Stop):
                    final.parse_release(encode(dict(RECEIPT, **{key: value})))
            with self.assertRaises(origin.Stop):
                final.parse_release(encode({k: v for k, v in RECEIPT.items() if k != key}))
        for changes in ({"collect_nothing": True}, {"collect_nothing": 18},
                        {"retention_days": 0}, {"retention_days": 365.0},
                        {"site": "goatcounter.ausmalwiese.invalid"},
                        {"application_sha": "bad"}, {"evidence_sha256": "bad"},
                        {"peer": dict(RECEIPT["peer"], uid=0)}, {"unknown": True}):
            with self.subTest(changes=changes), self.assertRaises(origin.Stop):
                final.parse_release(encode(dict(RECEIPT, **changes)))
        with self.assertRaises(origin.Stop):
            final.parse_release(b'{"schema":"x","schema":"y"}')

    def test_missing_or_unapproved_release_stops_before_socket_or_credential(self):
        for result in (FileNotFoundError(), encode(dict(RECEIPT, legal_release=False))):
            with mock.patch.object(final, "require_identity"), mock.patch.object(
                    final, "trusted_directory"), mock.patch.object(
                    final, "activated_socket") as activate, mock.patch.object(
                    origin, "Catalog") as catalog, mock.patch.object(
                    origin, "read_regular") as read:
                if isinstance(result, Exception):
                    read.side_effect = result
                else:
                    read.return_value = result
                with self.assertRaises((FileNotFoundError, origin.Stop)):
                    final.serve()
                read.assert_called_once_with(final.RELEASE_PATH, 4096, root_owned=True)
                activate.assert_not_called()
                catalog.assert_not_called()

    def test_exact_wiring_with_synthetic_dependencies(self):
        with mock.patch.object(final, "require_identity"), mock.patch.object(
                final, "trusted_directory"), mock.patch.object(
                final, "activated_socket") as activate, mock.patch.object(
                origin, "Catalog") as catalog, mock.patch.object(
                origin, "read_regular", side_effect=[encode(RECEIPT), b"synthetic-count-fixture"]) as read, mock.patch.object(
                origin, "FinalDatagramCollector") as collector, mock.patch.object(
                origin, "send_final_once") as sender, mock.patch.object(
                final, "notify_ready") as ready, mock.patch.object(
                final.signal, "signal"), mock.patch.dict(
                os.environ, {"CREDENTIALS_DIRECTORY": "/run/credentials/synthetic"}, clear=True):
            final.serve()
            self.assertEqual(read.call_args_list, [
                mock.call(final.RELEASE_PATH, 4096, root_owned=True),
                mock.call(Path("/run/credentials/synthetic") / final.CREDENTIAL, 512)])
            args, kwargs = collector.call_args
            self.assertEqual(args[:3], (activate.return_value.__enter__.return_value,
                                       (101, 101), catalog.return_value))
            self.assertEqual(kwargs, {"legal_release": True, "aggregate_site_verified": True})
            args[3](b"synthetic-body")
            sender.assert_called_once_with(b"synthetic-body", b"synthetic-count-fixture")
            ready.assert_called_once_with()
            collector.return_value.serve.assert_called_once_with()

    def test_activation_rejects_wrong_descriptor_and_permissions(self):
        env = {"LISTEN_PID": str(os.getpid()), "LISTEN_FDS": "1",
               "LISTEN_FDNAMES": "origin-final"}
        listener = mock.Mock(family=socket.AF_UNIX, type=socket.SOCK_DGRAM)
        listener.getsockname.return_value = final.SOCKET_PATH
        listener.getsockopt.return_value = 1
        info = SimpleNamespace(st_mode=stat.S_IFSOCK | 0o660,
                               st_uid=os.geteuid(), st_gid=os.getegid())
        with mock.patch.dict(os.environ, dict(env, LISTEN_FDNAMES="origin"), clear=True), mock.patch.object(
                final.socket, "socket") as create:
            with self.assertRaises(origin.Stop):
                final.activated_socket()
            create.assert_not_called()
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
                final.socket, "socket", return_value=listener), mock.patch.object(
                os, "set_inheritable"), mock.patch.object(
                final, "trusted_directory"), mock.patch.object(os, "lstat", return_value=info):
            self.assertIs(final.activated_socket(), listener)
            listener.getsockopt.return_value = 0
            with self.assertRaises(origin.Stop):
                final.activated_socket()
            listener.getsockopt.return_value = 1
            info.st_mode = stat.S_IFSOCK | 0o666
            with self.assertRaises(origin.Stop):
                final.activated_socket()
            self.assertEqual(listener.close.call_count, 2)


class SourceUnitTests(unittest.TestCase):
    stem = "ausmalwiese-goatcounter-origin-final"

    def test_separate_static_units(self):
        service = (ROOT / "ops/systemd" / (self.stem + ".service")).read_text()
        sock = (ROOT / "ops/systemd" / (self.stem + ".socket")).read_text()
        for value in ("ListenDatagram=" + final.SOCKET_PATH, "PassCredentials=yes",
                      "FileDescriptorName=origin-final", "SocketMode=0660", "RemoveOnStop=yes"):
            self.assertIn(value, sock)
        for value in ("Requisite=ausmalwiese-goatcounter.service", "Type=notify",
                      "Restart=no", "IPAddressDeny=any", "IPAddressAllow=localhost",
                      "LoadCredential=origin-final-count-token:", "StandardError=null"):
            self.assertIn(value, service)
        for unit in (service, sock):
            self.assertIn("ConditionPathExists=" + str(final.RELEASE_PATH), unit)
            self.assertNotIn("[Install]", unit)
            self.assertNotIn("pageview-token", unit)
            self.assertNotIn("ListenStream=", unit)

    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd parser unavailable")
    def test_offline_systemd_parser(self):
        with tempfile.TemporaryDirectory(prefix="origin-final-units-") as temp:
            root = Path(temp)
            service = (ROOT / "ops/systemd" / (self.stem + ".service")).read_text()
            lines = ["ExecStart=/usr/bin/true" if line.startswith("ExecStart=") else line
                     for line in service.splitlines()]
            (root / (self.stem + ".service")).write_text("\n".join(lines) + "\n")
            shutil.copyfile(ROOT / "ops/systemd" / (self.stem + ".socket"),
                            root / (self.stem + ".socket"))
            (root / "ausmalwiese-goatcounter.service").write_text(
                "[Unit]\nDescription=Synthetic backend\n[Service]\nExecStart=/usr/bin/true\n")
            result = subprocess.run(["systemd-analyze", "--man=no", "verify",
                                     str(root / (self.stem + ".service")),
                                     str(root / (self.stem + ".socket"))],
                                    env=dict(os.environ, SYSTEMD_UNIT_PATH=str(root) + ":"),
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
