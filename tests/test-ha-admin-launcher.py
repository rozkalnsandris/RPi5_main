#!/usr/bin/env python3
"""Synthetic only: never launch systemd or contact Home Assistant."""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))
import ha_admin_launcher as launch

SOURCE = 'a' * 40
RELEASE = {'source': SOURCE, 'manifest_sha256': 'b' * 64, 'plan_sha256': launch.probe_plan(SOURCE)}
PERMIT = dict(RELEASE, operation='probe', target='127.0.0.1:8123', expires_unix=1100, sandbox_preflight_pass=True)


class Tests(unittest.TestCase):
    def test_plan_and_permit(self):
        launch.permit_matches(PERMIT, RELEASE, 1000)
        for change in ({'operation': 'dry-run-once'}, {'target': 'example.invalid'}, {'source': 'c' * 40},
                       {'plan_sha256': 'd' * 64}, {'manifest_sha256': 'e' * 64}, {'expires_unix': 1000},
                       {'expires_unix': 1901}, {'sandbox_preflight_pass': False}, {'extra': 1}):
            with self.assertRaises(launch.Refused):
                launch.permit_matches(PERMIT | change, RELEASE, 1000)
        self.assertNotEqual(launch.probe_plan(SOURCE), launch.probe_plan('b' * 40))

    def test_client_plan_binding(self):
        import ha_admin_api as api
        op = api.registry({'alias': 'Synthetic', 'sequence': []})['probe']
        self.assertEqual(api.plan('probe', op, SOURCE), RELEASE['plan_sha256'])

    def test_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payloads = {name: name.encode() for name in launch.FILES}
            files = {name: launch.sha(raw) for name, raw in payloads.items()}
            for name, raw in payloads.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            manifest = root / 'release.json'
            manifest.write_text(json.dumps({'source': SOURCE, 'files': files}))
            with patch.object(launch, 'ROOT', root), patch.object(launch, 'checked'), patch.dict(launch.WHEELS, {n: files[n] for n in launch.WHEELS}):
                self.assertEqual(launch.manifest()['plan_sha256'], RELEASE['plan_sha256'])
                (root / launch.CLIENT).write_bytes(b'tampered')
                with self.assertRaises(launch.Refused):
                    launch.manifest()
                (root / launch.CLIENT).write_bytes(payloads[launch.CLIENT])
                manifest.write_text(json.dumps({'source': SOURCE, 'files': files | {'unexpected': 'a' * 64}}))
                with self.assertRaises(launch.Refused):
                    launch.manifest()
            self.assertEqual(len(launch.WHEELS), 2)
            self.assertIn('1637db62fad1dc833276dded54215f2c7fa46912301a24bd94d45d46a011ceec', launch.WHEELS.values())
            self.assertIn('10892704fc220243f5305762e276552a0395f7beb4dbf9b14ec8fd43b57f126c', launch.WHEELS.values())

    def test_verified_wheel_archive_imports(self):
        wheel_dir = os.environ.get('HA_ADMIN_WHEEL_DIR')
        if wheel_dir is None:
            self.skipTest('exact ARM64 wheels supplied by balcony CI')
        paths = [Path(wheel_dir) / Path(name).name for name in launch.WHEELS]
        for path, digest in zip(paths, launch.WHEELS.values()):
            self.assertEqual(launch.sha(path.read_bytes()), digest)
        code = "import sys; sys.path[:0] = sys.argv[1:]; import yaml, websockets; from websockets.sync.client import connect; assert yaml.__version__ == '6.0.3' and websockets.__version__ == '16.0'; assert yaml.safe_load('key: value') == {'key': 'value'}; assert any(yaml.__file__.startswith(p + '/') for p in sys.argv[1:]); assert any(websockets.__file__.startswith(p + '/') for p in sys.argv[1:])"
        subprocess.run([sys.executable, '-ISB', '-c', code, *map(str, paths)], check=True, timeout=15)

    def test_metadata_no_symlinks_writable_parents_or_hardlinks(self):
        path = Path('/trusted/sub/file')
        def metadata(p):
            return SimpleNamespace(st_mode=(stat.S_IFREG | 0o600) if p == path else (stat.S_IFDIR | 0o755), st_uid=0, st_nlink=1)
        with patch.object(Path, 'lstat', metadata), patch.object(Path, 'open', side_effect=AssertionError('content read')):
            launch.checked(path, private=True)
        for target, changes in ((path.parent, {'st_mode': stat.S_IFDIR | 0o775}), (path.parent, {'st_uid': 1000}),
                                (path, {'st_mode': stat.S_IFLNK | 0o777}), (path, {'st_nlink': 2}),
                                (path, {'st_mode': stat.S_IFREG | 0o644}), (path, {'st_uid': 1000})):
            def bad(p):
                m = metadata(p)
                if p == target:
                    vars(m).update(changes)
                return m
            with patch.object(Path, 'lstat', bad), self.assertRaises(launch.Refused):
                launch.checked(path, private=True)

    def test_systemd_canonical_binary(self):
        path = Path('/usr/lib/systemd/systemd')
        self.assertEqual(launch.SYSTEMD, str(path))

        def metadata(p):
            self.assertNotEqual(p, Path('/usr/bin/systemd'))
            return SimpleNamespace(st_mode=(stat.S_IFREG | 0o755) if p == path else (stat.S_IFDIR | 0o755), st_uid=0, st_nlink=1)

        with patch.object(Path, 'lstat', metadata), patch.object(launch.subprocess, 'run', return_value=SimpleNamespace(stdout=b'systemd 252 (252.1)\n')) as run:
            launch.require_systemd_252()
            run.assert_called_once_with([str(path), '--version'], env=launch.ENV, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=4, check=True)

        for target, changes in ((path, {'st_mode': stat.S_IFLNK | 0o777}), (path, {'st_uid': 1000}),
                                (path, {'st_nlink': 2}), (path, {'st_mode': stat.S_IFREG | 0o775}),
                                (path.parent, {'st_mode': stat.S_IFDIR | 0o775}),
                                (path.parent, {'st_mode': stat.S_IFLNK | 0o777}),
                                (path.parent, {'st_uid': 1000})):
            with self.subTest(target=target, changes=changes):
                def bad(p):
                    m = metadata(p)
                    if p == target:
                        vars(m).update(changes)
                    return m
                with patch.object(Path, 'lstat', bad), patch.object(launch.subprocess, 'run') as run:
                    with self.assertRaises(launch.Refused):
                        launch.require_systemd_252()
                    run.assert_not_called()

        with patch.object(Path, 'lstat', metadata), patch.object(launch.subprocess, 'run', return_value=SimpleNamespace(stdout=b'systemd 253\n')):
            with self.assertRaises(launch.Refused):
                launch.require_systemd_252()

    def test_sandbox_diagnostic_self_test(self):
        path = ROOT / 'ops/lib/ha_admin_sandbox_preflight.py'
        proc = subprocess.run([sys.executable, '-ISB', str(path), '--self-test'],
                              capture_output=True, text=True, timeout=15, check=True)
        self.assertEqual(proc.stdout.strip(), 'OFFLINE_SELF_TEST_PASS')
        self.assertEqual(proc.stderr, '')

    def test_command_fixed_and_no_secret(self):
        argv = launch.command(RELEASE)
        self.assertEqual(argv[0], '/usr/bin/systemd-run')
        for p in ('DynamicUser=yes', 'User=' + launch.USER, 'ProtectHome=yes', 'ProtectSystem=strict',
                  'NoNewPrivileges=yes', 'CapabilityBoundingSet=', 'LimitCORE=0', 'IPAddressDeny=any',
                  'IPAddressAllow=127.0.0.1/32', 'Restart=no', 'RuntimeMaxSec=45s'):
            self.assertIn('--property=' + p, argv)
        self.assertIn('--property=LoadCredentialEncrypted=ha-admin-api:/etc/credstore.encrypted/ha-admin-api', argv)
        self.assertEqual(argv[argv.index('--') + 1:], [launch.PYTHON, '-ISB', str(launch.ROOT / launch.LAUNCHER), '--worker', SOURCE, RELEASE['manifest_sha256'], RELEASE['plan_sha256']])
        self.assertEqual(set(launch.ENV), {'PATH', 'LANG', 'LC_ALL'})

    def test_pipe(self):
        sample = b'synthetic-only.test'
        fd = launch.pipe_secret(sample)
        try:
            self.assertTrue(stat.S_ISFIFO(os.fstat(fd).st_mode))
            self.assertEqual(os.read(fd, 100), sample)
            self.assertEqual(os.read(fd, 1), b'')
        finally:
            os.close(fd)
        for invalid in (b'', b'not valid', b'x' * 4097, b'a\nb'):
            with self.assertRaises(launch.Refused):
                launch.pipe_secret(invalid)

    def test_consumed_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'consumed'
            launch.consume(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                launch.consume(path)
            self.assertTrue(path.exists())

    def test_result_sanitized(self):
        self.assertEqual(launch.result(b'{"version":"2026.11.0","result":true}'), {'version': '2026.11.0', 'result': True})
        for bad in (b'{"version":"private","result":true}', b'{"version":"2026.11.0","result":1}',
                    b'{"version":"2026.11.0","result":true,"private":"synthetic-only"}',
                    b'{"version":"2026.11.0","result":true,"result":true}', b'x' * 1025):
            with self.assertRaises((launch.Refused, ValueError)):
                launch.result(bad)

    def test_dispatch_once_and_fail_closed(self):
        for outcome in (subprocess.TimeoutExpired('synthetic-only', 65), subprocess.CalledProcessError(1, 'synthetic-only'),
                        SimpleNamespace(stdout=b'{"secret":"synthetic-only"}')):
            with tempfile.TemporaryDirectory() as tmp, patch.object(launch, 'STATE', Path(tmp)), \
                    patch.object(launch, 'host_preflight', return_value=RELEASE), patch.object(launch, 'checked'), \
                    patch.object(launch, 'read_public', return_value=json.dumps(PERMIT).encode()), \
                    patch.object(launch.time, 'time', return_value=1000), patch.object(launch.subprocess, 'run') as run:
                if isinstance(outcome, Exception):
                    run.side_effect = outcome
                else:
                    run.return_value = outcome
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(launch.main(['probe']), 1)
                    self.assertEqual(launch.main(['probe']), 1)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(out.getvalue().splitlines(), ['{"status":"STOP_UNKNOWN_NO_RETRY"}'] * 2)
                self.assertTrue((Path(tmp) / 'probe.consumed').exists())

    def test_unknown_arguments_and_root_worker(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(launch, 'host_preflight') as preflight, patch.object(launch.os, 'geteuid', return_value=0):
            self.assertEqual(launch.main(['probe', 'arbitrary']), 1)
            self.assertEqual(launch.main(['provision']), 1)
            self.assertEqual(launch.main(['--worker', SOURCE, 'b' * 64, 'c' * 64]), 1)
        preflight.assert_not_called()
        self.assertEqual(out.getvalue().splitlines(), ['{"status":"BLOCKED"}'] * 3)


if __name__ == '__main__':
    unittest.main()
