import fcntl
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))
from coloring_pages_replacement_reservation_v1 import Block, ROOT_NAME, guard_ordinary_writer, locked_store


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lock = self.root / '.lock'
        self.lock.touch(mode=0o600)
        self.uid, self.gid = os.geteuid(), os.getegid()
        self.binding = dict(request_id='1'*32, manifest_sha256='2'*64,
                            catalog_sha256='3'*64, activity_id='0123456', page_index=2,
                            prepared_sha256='4'*64, prepared_bytes=100,
                            executor_digest='sha256:'+'5'*64)

    def store(self):
        return locked_store(self.lock, self.uid, self.gid)

    def test_exclusion_and_replay(self):
        with self.store() as s:
            s.ordinary_guard()
            s.reserve(self.binding)
        with self.store() as s:
            with self.assertRaises(Block):
                s.ordinary_guard()
            s.advance(self.binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256': 'a'*64})
        with self.store() as s:
            with self.assertRaises(Block):
                s.advance(self.binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256': 'a'*64})
            with self.assertRaises(Block):
                s.advance(dict(self.binding, page_index=3), 'DISPATCH_INTENT', 'LOCAL_VERIFIED', {})
            local = dict(outcome='COMMITTED', catalog_sha256='6'*64,
                         writer_receipt_sha256='7'*64, termination_sha256='8'*64)
            s.advance(self.binding, 'DISPATCH_INTENT', 'LOCAL_VERIFIED', local)
            sitemap = dict(catalog_sha256='6'*64, prior_sitemap_sha256='9'*64,
                           candidate_sitemap_sha256='a'*64, generator_sha256='b'*64,
                           sitemap_executor_sha256='c'*64)
            with self.assertRaises(Block):
                s.advance(self.binding, 'LOCAL_VERIFIED', 'SITEMAP_READY', dict(sitemap, catalog_sha256='0'*64))
            s.advance(self.binding, 'LOCAL_VERIFIED', 'SITEMAP_READY', sitemap)
            public = dict(catalog_sha256='6'*64, sitemap_sha256='a'*64, public_evidence_sha256='d'*64)
            s.advance(self.binding, 'SITEMAP_READY', 'PUBLIC_VERIFIED', public)
            s.release(self.binding, {'terminal_evidence_sha256':'e'*64})
            s.ordinary_guard()
            with self.assertRaises(Block):
                s.reserve(self.binding)
            self.assertTrue((s.root / self.binding['request_id'] / '5.json').is_file())

    def test_other_process_cannot_acquire(self):
        with self.store():
            code = 'import fcntl,sys; f=open(sys.argv[1],"r+b"); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)'
            result = subprocess.run([sys.executable, '-c', code, str(self.lock)], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        with self.store() as s:
            s.ordinary_guard()

    def test_interrupted_transition_blocks(self):
        with self.store() as s:
            s.reserve(self.binding)
            with patch('coloring_pages_replacement_reservation_v1.os.replace', side_effect=OSError('injected')):
                with self.assertRaises(OSError):
                    s.advance(self.binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256': 'a'*64})
        with self.store() as s:
            with self.assertRaises(Block):
                s.ordinary_guard()
            with self.assertRaises(Block):
                s.load()

    def test_corrupt_and_symlink(self):
        with self.store() as s:
            s.reserve(self.binding)
            path = s.active / 'current.json'
            path.unlink()
            path.symlink_to(self.root / 'absent')
            with self.assertRaises(Block):
                s.load()
            with self.assertRaises(Block):
                s.ordinary_guard()

    def test_lock_inode_drift(self):
        with self.store() as s:
            self.lock.rename(self.root / 'old-lock')
            self.lock.touch(mode=0o600)
            with self.assertRaises(Block):
                s.reserve(self.binding)
        self.assertFalse((self.root / ROOT_NAME).exists())

    def test_bad_binding(self):
        with self.store() as s:
            for binding in [dict(self.binding, page_index=True), dict(self.binding, request_id='../x'), dict(self.binding, prepared_bytes=0), dict(self.binding, executor_digest='latest')]:
                with self.assertRaises(Block):
                    s.reserve(binding)
            s.ordinary_guard()

    def test_process_exit_keeps_reservation(self):
        code = ("import os,sys,json; sys.path.insert(0,sys.argv[1]); "
                "from coloring_pages_replacement_reservation_v1 import locked_store; "
                "store=locked_store(sys.argv[2],os.geteuid(),os.getegid()); "
                "store.__enter__().reserve(json.loads(sys.argv[3])); os._exit(23)")
        import json
        result = subprocess.run([sys.executable, '-c', code, str(ROOT / 'ops/lib'),
                                 str(self.lock), json.dumps(self.binding)], timeout=5)
        self.assertEqual(result.returncode, 23)
        with self.store() as s:
            with self.assertRaises(Block):
                s.ordinary_guard()
            self.assertEqual(s.load()['phase'], 'RESERVED')

    def test_no_change_and_early_release(self):
        with self.store() as s:
            s.reserve(self.binding)
            with self.assertRaises(Block):
                s.release(self.binding, {'terminal_evidence_sha256':'e'*64})
            s.advance(self.binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256':'a'*64})
            local = dict(outcome='NO_CHANGE', catalog_sha256='6'*64,
                         writer_receipt_sha256='7'*64, termination_sha256='8'*64)
            with self.assertRaises(Block):
                s.advance(self.binding, 'DISPATCH_INTENT', 'LOCAL_VERIFIED', local)
            local['catalog_sha256'] = self.binding['catalog_sha256']
            s.advance(self.binding, 'DISPATCH_INTENT', 'LOCAL_VERIFIED', local)
            with self.assertRaises(Block):
                s.ordinary_guard()

    def test_ordinary_guard_rejects_malformed_root_and_active(self):
        root = self.root / ROOT_NAME
        with self.lock.open('r+b') as handle:
            fd = handle.fileno()
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            guard_ordinary_writer(self.lock, fd, self.uid, self.gid)
            root.symlink_to(self.root / 'absent')
            with self.assertRaises(RuntimeError):
                guard_ordinary_writer(self.lock, fd, self.uid, self.gid)
            root.unlink()
            root.mkdir(mode=0o755)
            root.chmod(0o755)
            with self.assertRaises(RuntimeError):
                guard_ordinary_writer(self.lock, fd, self.uid, self.gid)
            root.chmod(0o700)
            (root / 'active').symlink_to(self.root / 'absent')
            with self.assertRaises(RuntimeError):
                guard_ordinary_writer(self.lock, fd, self.uid, self.gid)

    def test_active_inode_drift(self):
        with self.store() as s:
            s.reserve(self.binding)
            s.active.rename(s.root / 'retained')
            s.active.mkdir(mode=0o700)
            with self.assertRaises(Block):
                s.load()

if __name__ == '__main__':
    unittest.main()
