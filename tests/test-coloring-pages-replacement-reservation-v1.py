import ast
import fcntl
import hashlib
import inspect
import stat
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))
from coloring_pages_replacement_reservation_v1 import (Block, ROOT_NAME, PARTICIPANTS, digest_record,
                                                       guard_ordinary_writer, locked_store)


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lock = self.root / '.lock'
        self.lock.touch(mode=0o600)
        self.uid, self.gid = os.geteuid(), os.getegid()
        self.inventory = {name: {'status': status, 'evidence_sha256': 'f'*64}
                          for name, status in PARTICIPANTS.items()}
        self.binding = dict(request_id='1'*32, manifest_sha256='2'*64,
                            catalog_sha256='3'*64, activity_id='0123456', page_index=2,
                            prepared_sha256='4'*64, prepared_bytes=100,
                            executor_digest='sha256:'+'5'*64, inventory_sha256=digest_record(self.inventory))

    def store(self):
        return locked_store(self.lock, self.uid, self.gid)

    def test_exclusion_and_replay(self):
        with self.store() as s:
            s.ordinary_guard()
            s.reserve(self.binding, self.inventory)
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
                s.reserve(self.binding, self.inventory)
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
            s.reserve(self.binding, self.inventory)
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
            s.reserve(self.binding, self.inventory)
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
                s.reserve(self.binding, self.inventory)
        self.assertFalse((self.root / ROOT_NAME).exists())

    def test_bad_binding(self):
        with self.store() as s:
            for binding in [dict(self.binding, page_index=True), dict(self.binding, request_id='../x'), dict(self.binding, prepared_bytes=0), dict(self.binding, executor_digest='latest')]:
                with self.assertRaises(Block):
                    s.reserve(binding, self.inventory)
            s.ordinary_guard()

    def test_process_exit_keeps_reservation(self):
        code = ("import os,sys,json; sys.path.insert(0,sys.argv[1]); "
                "from coloring_pages_replacement_reservation_v1 import locked_store; "
                "store=locked_store(sys.argv[2],os.geteuid(),os.getegid()); "
                "store.__enter__().reserve(json.loads(sys.argv[3]),json.loads(sys.argv[4])); os._exit(23)")
        import json
        result = subprocess.run([sys.executable, '-c', code, str(ROOT / 'ops/lib'),
                                 str(self.lock), json.dumps(self.binding), json.dumps(self.inventory)], timeout=5)
        self.assertEqual(result.returncode, 23)
        with self.store() as s:
            with self.assertRaises(Block):
                s.ordinary_guard()
            self.assertEqual(s.load()['phase'], 'RESERVED')

    def test_no_change_and_early_release(self):
        with self.store() as s:
            s.reserve(self.binding, self.inventory)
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

    def test_legacy_or_unknown_writer_blocks_admission(self):
        with self.store() as s:
            for name in PARTICIPANTS:
                incomplete = dict(self.inventory)
                del incomplete[name]
                with self.assertRaises(Block):
                    s.reserve(dict(self.binding, inventory_sha256=digest_record(incomplete)), incomplete)
            for name, status in PARTICIPANTS.items():
                if status != 'EXCLUDED':
                    continue
                unsafe = dict(self.inventory, **{name: {'status': 'REACHABLE', 'evidence_sha256': 'f'*64}})
                with self.assertRaises(Block):
                    s.reserve(dict(self.binding, inventory_sha256=digest_record(unsafe)), unsafe)
            unknown = dict(self.inventory, unknown={'status': 'EXCLUDED', 'evidence_sha256': 'f'*64})
            with self.assertRaises(Block):
                s.reserve(dict(self.binding, inventory_sha256=digest_record(unknown)), unknown)
            s.ordinary_guard()

    def test_inventory_drift_blocks_transition(self):
        with self.store() as s:
            s.reserve(self.binding, self.inventory)
            path = s.active / 'inventory.json'
            path.write_bytes(b'{}\n')
            with self.assertRaises(Block):
                s.advance(self.binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256':'a'*64})
            with self.assertRaises(Block):
                s.ordinary_guard()

    def test_active_inode_drift(self):
        with self.store() as s:
            s.reserve(self.binding, self.inventory)
            s.active.rename(s.root / 'retained')
            s.active.mkdir(mode=0o700)
            with self.assertRaises(Block):
                s.load()

class SourceWiringTests(unittest.TestCase):
    GUARDED = {
        'ops/bin/coloring-pages-admin-publish': 'acquire_catalog_lock',
        'scripts/ausmalwiese_catalog_classification_apply_v1.py': 'acquire_lock',
        'scripts/ausmalwiese_category_topic_public_projection_v1.py': 'acquire_lock',
        'scripts/ausmalwiese_taxonomy_expansion_apply_v1.py': 'acquire_lock',
        'scripts/ausmalwiese-category-topic-links-bulk-v1.py': 'apply',
    }
    PINNED = {
        'ops/bin/coloring-pages-drive-ingest': '62b0433126145df78a33170b06c148ad1e25d88a',
        'ops/bin/coloring-pages-sitemap-publish': 'a0b9f0bcca18998e8bfc12ae78e9ea56c78978b3',
        'ops/bin/ausmalwiese-sitemap-writer-gate': 'e0f91b75db2405e3d818c80e4e7e7e75079e5a1e',
        'ops/bin/ausmalwiese-catalog-hide': '1a60ac396e344b6248cbc2c62b3aae97900f8803',
        'ops/bin/ausmalwiese-catalog-hide-alphabet-nr-20261021': 'd6df29d0c621c9971fc580812e487664e87622d5',
        'ops/bin/ausmalwiese-catalog-hide-alphabet-nr-stale-sitemap-20261021': 'e3a87a992c9b0c5ce32a0918171318a408b055c6',
    }

    def functions(self, path):
        return {node.name: node for node in ast.parse((ROOT / path).read_text()).body
                if isinstance(node, ast.FunctionDef)}

    def test_pinned_legacy_sources_include_reviewed_guards(self):
        for path, digest in self.PINNED.items():
            raw = (ROOT / path).read_bytes()
            self.assertEqual(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw,
                                          usedforsecurity=False).hexdigest(), digest, path)

    def test_new_legacy_guards_before_mutation(self):
        canonical = ast.dump(ast.parse(inspect.getsource(guard_ordinary_writer)).body[0])
        entrypoints=['acquire_lock','locked','validate_lock','guard','guard','guard']
        for (path,_),entrypoint in zip(self.PINNED.items(),entrypoints):
            functions=self.functions(path)
            self.assertEqual(ast.dump(functions['guard_ordinary_writer']),canonical,path)
            nodes=list(ast.walk(functions[entrypoint]))
            flocks=[n.lineno for n in nodes if isinstance(n,ast.Call) and
                    isinstance(n.func,ast.Attribute) and n.func.attr=='flock']
            guards=[n.lineno for n in nodes if isinstance(n,ast.Call) and
                    isinstance(n.func,ast.Name) and n.func.id=='guard_ordinary_writer']
            self.assertEqual(len(flocks),1,path)
            self.assertEqual(len(guards),1,path)
            self.assertLess(flocks[0],guards[0],path)

    def test_all_guarded_sources_use_identical_guard_under_flock(self):
        canonical = ast.dump(ast.parse(inspect.getsource(guard_ordinary_writer)).body[0])
        for path, entrypoint in self.GUARDED.items():
            functions = self.functions(path)
            self.assertEqual(ast.dump(functions['guard_ordinary_writer']), canonical, path)
            flocks, guards = [], []
            for name, function in functions.items():
                if name == 'guard_ordinary_writer':
                    continue
                for node in ast.walk(function):
                    if not isinstance(node, ast.Call):
                        continue
                    if isinstance(node.func, ast.Attribute) and node.func.attr == 'flock':
                        flocks.append((name, node.lineno))
                    if isinstance(node.func, ast.Name) and node.func.id == 'guard_ordinary_writer':
                        guards.append((name, node.lineno))
            # recover_replacement flocks without the guard on purpose: the
            # guard would block on the very reservation recovery releases,
            # after verifying the replacement is already published.
            allowed_flocks = [entrypoint] + (
                ['recover_replacement']
                if path == 'ops/bin/coloring-pages-admin-publish' else [])
            self.assertEqual(sorted(x[0] for x in flocks), sorted(allowed_flocks), path)
            self.assertEqual([x[0] for x in guards], [entrypoint], path)
            self.assertLess(flocks[0][1], guards[0][1], path)
        functions = self.functions('ops/bin/coloring-pages-admin-publish')
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                            and node.func.id == 'acquire_catalog_lock' for node in ast.walk(functions['run_job'])))

    def test_existing_acquisition_functions_block_reservation_and_close_lock(self):
        def stop(message):
            raise Block(message)
        for path, entrypoint in self.GUARDED.items():
            if entrypoint == 'apply':
                continue  # full historical apply requires its separate immutable plan
            functions = self.functions(path)
            body = ast.Module(body=[functions['guard_ordinary_writer'], functions[entrypoint]], type_ignores=[])
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                lock = root / '.lock'
                lock.touch(mode=0o600)
                ids = os.geteuid(), os.getegid()
                namespace = dict(Path=Path, os=os, stat=stat, fcntl=fcntl, stop=stop, Stop=Block,
                                 owner_ids=lambda: ids, LOCK=lock, PUBLISH_LOCK=lock)
                exec(compile(body, path, 'exec'), namespace)
                with namespace[entrypoint]() as handle:
                    self.assertFalse(handle.closed)
                reservation = root / ROOT_NAME
                reservation.mkdir(mode=0o700)
                (reservation / 'active').mkdir(mode=0o700)
                with self.assertRaises(Block, msg=path):
                    namespace[entrypoint]()
                with lock.open('r+b') as handle:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


if __name__ == '__main__':
    unittest.main()
