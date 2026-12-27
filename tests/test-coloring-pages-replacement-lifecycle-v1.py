#!/usr/bin/env python3
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))
import coloring_pages_replacement_lifecycle_v1 as model
from coloring_pages_replacement_lifecycle_v1 import writer, Block, CAT, ARCH, LEDGER, LOCK, RES, BACKUP_LOCK, MAINTENANCE_LOCK

ID = '1234567'


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='cp-replacement-fixture-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for path in ('public/media/' + ID, 'originals/' + ID, 'inbox', 'state/drive-ingest', 'state/backup', ARCH,
                     LEDGER + '/requests', LEDGER + '/staged'):
            (self.root / path).mkdir(parents=True, mode=0o700)
        self.lock = self.root / LOCK
        self.lock.touch(mode=0o600)
        (self.root / BACKUP_LOCK).touch(mode=0o600)
        (self.root / MAINTENANCE_LOCK).touch(mode=0o600)
        self.entry = {'id': ID, 'title': 'Fixture', 'category': 'lernen', 'pages': []}
        for i in range(1, 4):
            page = {role: f'/media/{ID}/{role}-{i}.{ext}' for role, ext in (('print', 'png'), ('preview', 'webp'))}
            self.entry['pages'].append(page)
            for role, url in page.items():
                self.put('public' + url, f'{role}-{i}'.encode())
            raw = f'original-{i}'.encode()
            self.put(f'originals/{ID}/source-{i}.png', raw)
            self.put(f'inbox/{ID}-{i}.png', raw)
        self.entry.update(self.entry['pages'][0], thumb=f'/media/{ID}/thumb.webp')
        self.put('public' + self.entry['thumb'], b'legacy thumb')
        self.put(CAT, writer.encoded([self.entry]))
        self.n = 0

    def put(self, path, raw):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_bytes(raw)
        path.chmod(0o600)

    def revise(self, i):
        self.n += 1
        request_id = f'{self.n:032x}'
        old_raw = (self.root / CAT).read_bytes()
        entry = writer.decode(old_raw)[0]
        state = self.root / LEDGER
        old = writer.slot_identity(self.root, state, ID, i, entry['pages'][i - 1], entry['thumb'])
        roles = {'master', 'print', 'preview'} | ({'thumb'} if i == 1 else set())
        payload = {role: f'fixture-{role}-{self.n}'.encode() for role in roles}
        identities = {role: writer.identity(raw) for role, raw in payload.items()}
        names = {'master': f'source-{i}-{identities["master"]["sha256"]}.png'}
        for role in roles - {'master'}:
            stem = role if role == 'thumb' else f'{role}-{i}'
            ext = 'png' if role == 'print' else 'webp'
            names[role] = f'{stem}-{identities[role]["sha256"]}.{ext}'
        pointers = {role: f'/media/{ID}/{name}' for role, name in names.items() if role != 'master'}
        prior = dict(entry['pages'][i - 1])
        if i == 1:
            prior['thumb'] = entry['thumb']
        request = {'schema': 'replace-activity-page-v1', 'request_id': request_id, 'activity_id': ID,
                   'page_index': i, 'catalog_sha256': writer.digest(old_raw),
                   'categories_sha256': 'a' * 64, 'topics_sha256': 'b' * 64,
                   'old': {k: old[k] for k in ('master', 'print', 'preview')}, 'prepared': identities['master']}
        record = {'activity_id': ID, 'page_index': i, 'request_id': request_id, 'pointers': pointers,
                  'identities': identities, 'source_filename': names['master'], 'prior_pointers': prior,
                  'prior_catalog_sha256': request['catalog_sha256']}
        entry['pages'][i - 1].update({k: pointers[k] for k in ('print', 'preview')})
        if i == 1:
            entry.update(pointers)
        raw = writer.encoded([entry])
        manifest = writer.encoded(request)
        intent = {'manifest_sha256': writer.digest(manifest), 'request': request, 'record': record,
                  'old_catalog_sha256': request['catalog_sha256'], 'candidate_catalog_sha256': writer.digest(raw)}
        job = f'{LEDGER}/requests/{request_id}'
        for name, value in (('intent.json', writer.encoded(intent)), ('manifest.json', manifest),
                            ('old_catalog.json', old_raw), ('catalog.json', raw),
                            ('committed.json', writer.encoded({'status': 'COMMITTED_LOCAL_ONLY', 'catalog_sha256': writer.digest(raw)}))):
            self.put(f'{job}/{name}', value)
        self.put(f'{LEDGER}/staged/{request_id}.json', manifest)
        self.put(f'{LEDGER}/{ID}/{i}/{identities["print"]["sha256"]}.json', writer.encoded(record))
        self.put(f'inbox/replacement-{request_id}-{ID}-{i}.png', payload['master'])
        for role, name in names.items():
            self.put(f'{job}/{name}', payload[role])
            self.put(f'originals/{ID}/{name}' if role == 'master' else 'public' + pointers[role], payload[role])
        self.put(CAT, raw)
        return job, pointers

    def snapshot(self):
        return model.backup_snapshot(self.lock)

    def transition(self, action):
        return model.lifecycle(self.lock, action, ID, writer.digest((self.root / CAT).read_bytes()))

    def test_legacy_and_revised_archive_restore_preserve_all_bytes(self):
        for index in (1, 2, 3, 2):
            self.revise(index)
        initial = self.snapshot()
        entry = writer.decode(initial[0][CAT][1])[0]
        self.transition('archive')
        archived = self.snapshot()
        self.assertEqual(writer.decode(archived[0][CAT][1]), [])
        self.assertEqual(writer.decode(archived[0][f'{ARCH}/{ID}.json'][1])['entry'], entry)
        self.transition('restore')
        restored = self.snapshot()
        self.assertEqual(restored[0][CAT], initial[0][CAT])
        for path, evidence in initial[0].items():
            self.assertEqual(restored[0][path], evidence)
        self.assertEqual(writer.decode(restored[0][f'{ARCH}/{ID}.json'][1])['state'], 'restored')
        with self.assertRaises(Block):
            self.transition('archive')
        with self.assertRaises(Block):
            self.transition('delete')

    def test_ordinary_indexed_archive_restore(self):
        initial = self.snapshot()
        self.transition('archive')
        self.transition('restore')
        self.assertEqual(self.snapshot()[0][CAT], initial[0][CAT])

    def test_backup_restore_acceptance_exact_inventory(self):
        self.revise(2)
        self.transition('archive')
        snapshot = self.snapshot()
        with tempfile.TemporaryDirectory(prefix='cp-replacement-fixture-') as name:
            other = Path(name)
            shutil.copytree(self.root, other, dirs_exist_ok=True)
            self.assertTrue(model.verify_restored(other / LOCK, snapshot))
            (other / f'inbox/{ID}-1.png').unlink()
            with self.assertRaises((Block, ValueError, OSError)):
                model.verify_restored(other / LOCK, snapshot)

    def test_missing_receipt_and_tampered_prior_bytes(self):
        job, pointers = self.revise(2)
        self.revise(2)
        path = self.root / ('public' + pointers['print'])
        original = path.read_bytes()
        path.write_bytes(b'changed')
        with self.assertRaises((Block, ValueError, OSError)):
            self.snapshot()
        path.write_bytes(original)
        (self.root / job / 'committed.json').unlink()
        with self.assertRaises((Block, ValueError, OSError)):
            self.snapshot()

    def test_archived_stable_bytes_drift(self):
        self.revise(2)
        self.transition('archive')
        self.put(f'originals/{ID}/source-1.png', b'changed')
        self.put(f'inbox/{ID}-1.png', b'changed')
        with self.assertRaises(Block):
            self.transition('restore')

    def test_unknown_inventory_and_stale_catalogue(self):
        with self.assertRaises(Block):
            model.lifecycle(self.lock, 'archive', ID, 'a' * 64)
        self.put('public/extra.bin', b'unexpected')
        with self.assertRaises(Block):
            self.snapshot()
        (self.root / 'public/extra.bin').unlink()
        self.put(f'{LEDGER}/{ID}/1/orphan.json', b'{}')
        with self.assertRaises(Block):
            self.snapshot()

    def test_active_reservation_and_independent_lock_contention(self):
        process = subprocess.Popen([sys.executable, '-c',
            'import fcntl,sys; f=open(sys.argv[1],"r+b"); fcntl.flock(f,fcntl.LOCK_EX); print("locked",flush=True); sys.stdin.read()',
            str(self.lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(process.stdout.readline().strip(), 'locked')
            with self.assertRaises(BlockingIOError):
                self.snapshot()
        finally:
            process.communicate(timeout=5)
        (self.root / RES / 'active').mkdir(parents=True, mode=0o700)
        with self.assertRaises(Block):
            self.snapshot()
        with self.assertRaises(Block):
            self.transition('archive')

    def test_backup_serialization_lock_order(self):
        with model.backup_serialization(self.root):
            with self.assertRaises(BlockingIOError):
                self.snapshot()
            # Lifecycle acquires only the publication lock; it does not invert the order.
            self.transition('archive')
        self.assertEqual(writer.decode(self.snapshot()[0][CAT][1]), [])

    def test_retained_reservation_complete_and_corrupt(self):
        from coloring_pages_replacement_reservation_v1 import PARTICIPANTS, digest_record, locked_store
        inventory = {name: {'status': status, 'evidence_sha256': 'a' * 64}
                     for name, status in PARTICIPANTS.items()}
        binding = {'request_id': 'a' * 32, 'manifest_sha256': 'b' * 64,
                   'catalog_sha256': 'c' * 64, 'activity_id': ID, 'page_index': 1,
                   'prepared_sha256': 'd' * 64, 'prepared_bytes': 1,
                   'executor_digest': 'sha256:' + 'e' * 64, 'inventory_sha256': digest_record(inventory)}
        with locked_store(self.lock, os.geteuid(), os.getegid()) as store:
            store.reserve(binding, inventory)
            store.advance(binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256': 'f' * 64})
            store.advance(binding, 'DISPATCH_INTENT', 'LOCAL_VERIFIED',
                          {'outcome': 'NO_CHANGE', 'catalog_sha256': 'c' * 64,
                           'writer_receipt_sha256': 'a' * 64, 'termination_sha256': 'a' * 64})
            store.advance(binding, 'LOCAL_VERIFIED', 'SITEMAP_READY',
                          {'catalog_sha256': 'c' * 64, 'prior_sitemap_sha256': 'a' * 64,
                           'candidate_sitemap_sha256': 'b' * 64, 'generator_sha256': 'a' * 64,
                           'sitemap_executor_sha256': 'a' * 64})
            store.advance(binding, 'SITEMAP_READY', 'PUBLIC_VERIFIED',
                          {'catalog_sha256': 'c' * 64, 'sitemap_sha256': 'b' * 64,
                           'public_evidence_sha256': 'a' * 64})
            store.release(binding, {'terminal_evidence_sha256': 'a' * 64})
        # A structurally complete chain without bound coordinator evidence is an orphan.
        with self.assertRaises((Block, ValueError)):
            self.snapshot()
        path = f'{RES}/{binding["request_id"]}/current.json'
        self.put(path, b'{}')
        with self.assertRaises((Block, ValueError)):
            self.snapshot()

    def test_lock_inode_drift_after_intent_stops_without_commit(self):
        original = (self.root / CAT).read_bytes()
        write = model.exclusive_write
        def swap(path, raw, mode):
            write(path, raw, mode)
            if path.name == f'{ID}.json':
                self.lock.unlink()
                self.lock.touch(mode=0o600)
        with patch.object(model, 'exclusive_write', swap):
            with self.assertRaises(Block):
                self.transition('archive')
        self.assertEqual((self.root / CAT).read_bytes(), original)
        with self.assertRaises(Block):
            self.snapshot()
        with self.assertRaises(Block):
            self.transition('archive')

    def test_interrupted_restore_is_not_replayed(self):
        self.revise(1)
        self.transition('archive')
        write = model.exclusive_write
        def fail(path, raw, mode):
            if path.name == '.lifecycle-catalog.next':
                raise OSError('synthetic interruption')
            write(path, raw, mode)
        with patch.object(model, 'exclusive_write', fail):
            with self.assertRaises(OSError):
                self.transition('restore')
        self.assertEqual(writer.decode((self.root / CAT).read_bytes()), [])
        with self.assertRaises(Block):
            self.transition('restore')
        with self.assertRaises(Block):
            self.snapshot()


class AdminGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'ops/bin/coloring-pages-admin-publish'
        loader = SourceFileLoader('lifecycle_admin', str(path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        cls.admin = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.admin)

    def test_revised_entry_has_no_legacy_lifecycle_guard(self):
        # Owner decision 2026-12-27: revised/versioned activities can be
        # archived, restored and deleted; the old guard functions are gone.
        admin = self.admin
        self.assertFalse(hasattr(admin, 'require_legacy_lifecycle'))
        self.assertFalse(hasattr(admin, 'require_legacy_delete_inventory'))
        source = (ROOT / 'ops/bin/coloring-pages-admin-publish').read_text()
        self.assertNotIn('page revision ledger requires reviewed lifecycle integration', source)

    def test_delete_inbox_files_collects_single_indexed_and_replacement(self):
        admin = self.admin
        with tempfile.TemporaryDirectory() as name:
            inbox = Path(name)
            for fname, raw in ((f'{ID}.png', b'a'), (f'{ID}-1.png', b'b'),
                               (f'{ID}-3.png', b'c'),
                               ('replacement-' + 'a' * 32 + f'-{ID}-1.png', b'd'),
                               ('replacement-' + 'b' * 32 + '-7654321-1.png', b'other'),
                               (f'{ID}-notes.txt', b'not-an-inbox-png')):
                (inbox / fname).write_bytes(raw)
            with patch.object(admin, 'INBOX', inbox):
                files = admin.inspect_delete_inbox_files(ID)
                self.assertEqual([f['name'] for f in files],
                                 [f'{ID}-1.png', f'{ID}-3.png', f'{ID}.png',
                                  'replacement-' + 'a' * 32 + f'-{ID}-1.png'])
                admin.delete_validated_inbox_files(ID, files)
                self.assertEqual(sorted(x.name for x in inbox.iterdir()),
                                 [f'{ID}-notes.txt',
                                  'replacement-' + 'b' * 32 + '-7654321-1.png'])

    def test_delete_inbox_files_rejects_tampered_file(self):
        admin = self.admin
        with tempfile.TemporaryDirectory() as name:
            inbox = Path(name)
            target = inbox / f'{ID}.png'
            target.write_bytes(b'original')
            with patch.object(admin, 'INBOX', inbox):
                files = admin.inspect_delete_inbox_files(ID)
                target.write_bytes(b'tampered!')
                with self.assertRaises(admin.Stop):
                    admin.delete_validated_inbox_files(ID, files)
                self.assertTrue(target.exists())

    def test_delete_preflight_precedes_mutation(self):
        source = (ROOT / 'ops/bin/coloring-pages-admin-publish').read_text()
        for method in ('handle_archive_delete', 'handle_catalog_delete'):
            section = source.split(f'    def {method}(self):', 1)[1].split('\n    def ', 1)[0]
            self.assertLess(section.index('inspect_delete_directory('), section.index('write_json_child('))
            self.assertLess(section.index('inspect_delete_inbox_files('), section.index('write_json_child('))
            self.assertLess(section.index('with acquire_catalog_lock()'), section.index('inspect_delete_inbox_files('))
        for method in ('handle_catalog_archive', 'handle_catalog_restore'):
            section = source.split(f'    def {method}(self):', 1)[1].split('\n    def ', 1)[0]
            self.assertNotIn('require_legacy_lifecycle(', section)

    def test_reviewed_backup_and_publication_source_pins(self):
        pins = {
            'ops/bin/rpi5-backup': 'abd5dff07328c2e3a20c9518be01cb2b8f7c711d',
            'ops/bin/rpi5-backup-serialized': '23abe529a36d31ec180bba23f7b00209c1a899e2',
            'ops/bin/coloring-pages-drive-ingest': '2364cc58c01ceed5b64b0d08e443b7912a8b9f34',
            'ops/bin/coloring-pages-sitemap-publish': '488b3fb8a17d467346ece140e49183c9b7ee1574',
            'ops/bin/ausmalwiese-sitemap-writer-gate': 'e0f91b75db2405e3d818c80e4e7e7e75079e5a1e',
            'ops/bin/ausmalwiese-catalog-hide': '1a60ac396e344b6248cbc2c62b3aae97900f8803',
            'ops/bin/ausmalwiese-catalog-hide-alphabet-nr-20261021': 'd6df29d0c621c9971fc580812e487664e87622d5',
            'ops/bin/ausmalwiese-catalog-hide-alphabet-nr-stale-sitemap-20261021': 'e3a87a992c9b0c5ce32a0918171318a408b055c6',
        }
        for path, blob in pins.items():
            with self.subTest(path=path):
                self.assertEqual(subprocess.check_output(['git', 'hash-object', str(ROOT / path)], text=True).strip(), blob)

    def test_backup_verifier_precedes_core_under_maintenance_lock(self):
        source=(ROOT/'ops/bin/rpi5-backup-serialized').read_text()
        self.assertLess(source.index('rpi5_acquire_exclusive_lock \\\n'),source.index('"$hook" verify-sources'))
        self.assertLess(source.index('"$hook" verify-sources'),
                        source.index('RPI5_MAINTENANCE_LOCK_FD="$shared_fd" "$BACKUP_CORE"'))


if __name__ == '__main__':
    unittest.main()
