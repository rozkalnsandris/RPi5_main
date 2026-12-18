import copy
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from functools import lru_cache
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))
import coloring_pages_replacement_execution_v1 as model
import coloring_pages_replacement_lifecycle_v1 as lifecycle
from coloring_pages_replacement_execution_v1 import pub, writer, reservation

ID = '0123456'
TOKEN = '1' * 32


def attestations():
    return {name: {'scope': 'SYNTHETIC_ONLY', 'status': status, 'sources': copy.deepcopy(model.SOURCE_PINS[name]),
                   'reachable': status == 'GUARDED', 'writer_contract_sha256': model.WRITER_SOURCE}
            for name, status in reservation.PARTICIPANTS.items()}


@lru_cache(maxsize=32)
def prepared_master(variant):
    image = Image.new('RGB', (2480, 3508), 'white')
    ImageDraw.Draw(image).rectangle((500 + variant * 3, 600, 1400, 1800), outline='black', width=12)
    output = io.BytesIO()
    image.save(output, format='PNG', dpi=(300, 300))
    return output.getvalue()


@lru_cache(maxsize=32)
def expected_derivatives(variant, index):
    return model.actual_derivatives(prepared_master(variant), index)


class Fixture:
    def __init__(self, count=3, index=2, no_change=False, *, sitemap=True):
        self.temp = tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX)
        self.root = Path(self.temp.name)
        self.lock = self.root / 'state/drive-ingest/.lock'
        self.index = index
        for path in ('public/media/' + ID, 'originals/' + ID, 'inbox', 'state/drive-ingest',
                     model.LEDGER, model.LEDGER + '/requests', model.LEDGER + '/staged', 'state/admin-publish/archive',
                     model.ADMIN, model.ADMIN + '/' + TOKEN, 'staging', 'state/backup'):
            (self.root / path).mkdir(parents=True, mode=0o700)
        self.lock.touch(mode=0o600)
        for path in (lifecycle.MAINTENANCE_LOCK, lifecycle.BACKUP_LOCK):
            (self.root / path).touch(mode=0o600)
        self.old = {'id': ID, 'title': 'Fixture', 'category': 'lernen', 'character': '',
                    'age': '3-6', 'difficulty': 'easy', 'language': 'de',
                    'unknown': {'preserve': [1, 2]}, 'pages': []}
        self.media = {}
        for i in range(1, count+1):
            master = prepared_master(i)
            payload = expected_derivatives(i, i)
            self.put(f'originals/{ID}/source-{i}.png', master)
            self.put(f'inbox/{ID}-{i}.png', master)
            page = {role: f'/media/{ID}/{role}-{i}.{ext}' for role, ext in (('print', 'png'), ('preview', 'webp'))}
            self.old['pages'].append(page)
            for role, url in page.items():
                self.media[url] = payload[role]
            if i == 1:
                self.old['thumb'] = f'/media/{ID}/thumb.webp'
                self.media[self.old['thumb']] = payload['thumb']
        self.old.update(self.old['pages'][0])
        for url, raw in self.media.items():
            self.put('public' + url, raw)
        self.before = writer.encoded([self.old])
        self.put('public/catalog.json', self.before).chmod(0o644)
        model.actual_bundle()
        from coloring_pages_categories import seed_from_source, serialize_registry
        from coloring_pages_topics import seed_from_source as seed_topics, serialize_registry as serialize_topics
        self.put('public/categories.json', serialize_registry(seed_from_source(model.ACTUAL_FIXTURE / 'metadata/categories.json')))
        self.put('public/topics.json', serialize_topics(seed_topics(model.ACTUAL_FIXTURE / 'metadata/topics.json')))
        old = writer.slot_identity(self.root, self.root / model.LEDGER, ID, index, self.old['pages'][index-1], self.old['thumb'])
        master = prepared_master(index if no_change else 99)
        self.manifest = {'schema': 'replace-activity-page-v1', 'request_id': TOKEN, 'activity_id': ID,
                         'page_index': index, 'catalog_sha256': pub.sha(self.before),
                         **{name + '_sha256': pub.sha((self.root / f'public/{name}.json').read_bytes()) for name in ('categories', 'topics')},
                         'old': {k: old[k] for k in ('master', 'print', 'preview')}, 'prepared': writer.identity(master)}
        self.directory = self.root / model.ADMIN / TOKEN
        self.record = {k: self.manifest[k] for k in ('request_id', 'activity_id', 'page_index', 'catalog_sha256')}
        self.record.update(old_preview=self.old['pages'][index-1]['preview'], state='DISPATCHING', manifest=self.manifest)
        self.put(self.directory.relative_to(self.root) / 'request.json', writer.encoded(self.record))
        self.prepared = self.put(self.directory.relative_to(self.root) / 'prepared.png', master)
        self.new = copy.deepcopy(self.old)
        if not no_change:
            for role, raw in expected_derivatives(99, index).items():
                if role == 'master':
                    continue
                stem = role if role == 'thumb' else f'{role}-{index}'
                ext = 'png' if role == 'print' else 'webp'
                url = f'/media/{ID}/{stem}-{pub.sha(raw)}.{ext}'
                self.media[url] = raw
                if role != 'thumb':
                    self.new['pages'][index-1][role] = url
                if index == 1:
                    self.new[role] = url
        self.after = writer.encoded([self.new])
        self.evidence = attestations()
        if sitemap:
            import coloring_pages_sitemap_candidate_v1 as candidate
            self.candidate = candidate
            generator = self.put('staging/generator.py', (ROOT / 'ops/lib/coloring_pages_sitemap_generator_candidate_v1.py').read_bytes())
            self.prior = candidate.invoke_generator(generator, self.root / 'public/catalog.json', pub.sha(self.before))
            with tempfile.TemporaryDirectory(prefix='cp-sitemap-input-') as name:
                next_cat = Path(name) / 'catalog.json'
                next_cat.write_bytes(self.after)
                xml = candidate.invoke_generator(generator, next_cat, pub.sha(self.after))
        else:
            self.candidate = model
            self.put('staging/generator.py', b'local fixture stand-in')
            self.prior, xml = b'prior', b'candidate'
        self.put('public/sitemap.xml', self.prior)
        self.put('staging/candidate.xml', xml)
        self.capture = dict(request_id=TOKEN, catalog_sha256=pub.sha(self.after), sitemap_sha256=pub.sha(xml),
                            responses={url: {'status': 200, 'body': raw} for url, raw in {'/catalog.json': self.after, '/sitemap.xml': xml, **self.media}.items()},
                            orders={'detail': [p['preview'] for p in self.new['pages']], 'print': [p['print'] for p in self.new['pages']], 'zip': [p['print'] for p in self.new['pages']]})

    def put(self, path, raw):
        p = self.root / path
        p.write_bytes(raw)
        p.chmod(0o600)
        return p

    def backend(self, fault=None, executor=None):
        return model.FixtureCoordinator(self.lock, self.evidence, frozenset({ID}), executor or model.executor_identity(), self.candidate, self.capture, fault)

    def phase(self):
        with reservation.locked_store(self.lock, os.geteuid(), os.getegid()) as store:
            return store.load()['phase']

    def execute(self, fault=None):
        return self.backend(fault).execute(self.manifest, self.prepared)


class Tests(unittest.TestCase):
    def fixture(self, *args, **kwargs):
        f = Fixture(*args, **kwargs)
        self.addCleanup(f.temp.cleanup)
        return f

    def test_source_pins_and_inventory(self):
        self.assertEqual(model.source_pins(), model.SOURCE_PINS)
        self.assertEqual(model.actual_bundle().source_identity(), model.WRITER_SOURCE)
        evidence = attestations()
        self.assertEqual(set(model.participant_inventory(evidence)), set(reservation.PARTICIPANTS))
        for bad in ('UNKNOWN', 'REACHABLE', 'INSTALLED'):
            altered = copy.deepcopy(evidence)
            altered['direct-importer-and-other-writers']['status'] = bad
            with self.assertRaises(reservation.Block):
                model.participant_inventory(altered)
        del evidence['backup-and-restore']
        with self.assertRaises(reservation.Block):
            model.participant_inventory(evidence)

    def test_full_process_first_middle_last_and_no_change(self):
        for count, index, no_change in ((2, 1, False), (3, 2, False), (12, 12, False), (2, 1, True)):
            with self.subTest(count=count, index=index, no_change=no_change):
                f = self.fixture(count, index, no_change)
                self.assertEqual(f.execute(), 'NO_CHANGE' if no_change else 'VERIFIED')
                self.assertEqual((f.root / 'public/catalog.json').read_bytes(), f.after)
                for url, expected in f.media.items():
                    actual = (f.root / ('public' + url)).read_bytes()
                    self.assertEqual(actual, expected)
                    with Image.open(io.BytesIO(actual)) as image:
                        image.load()
                        self.assertEqual(image.format, 'PNG' if url.endswith('.png') else 'WEBP')
                        if url.endswith('.png'):
                            self.assertEqual(image.size, (2480, 3508))
                self.assertTrue((f.root / model.RESERVATION / TOKEN / '5.json').is_file())
                with pub.ordinary_lock(f.lock, os.geteuid(), os.getegid()):
                    pass
                with self.assertRaises((reservation.Block, ValueError, OSError)):
                    f.execute()

    def test_lock_gap_excludes_independent_ordinary_writer(self):
        f = self.fixture()
        ctx = model.multiprocessing.get_context('spawn')
        class ProbeContext:
            def Process(self, **kw):
                process = ctx.Process(**kw)
                start = process.start
                def checked_start():
                    code = ('import sys,os; sys.path.insert(0,sys.argv[1]); '
                            'from coloring_pages_replacement_publication_v1 import ordinary_lock; '
                            'ordinary_lock(sys.argv[2],os.geteuid(),os.getegid()).__enter__()')
                    child = subprocess.run([sys.executable, '-c', code, str(ROOT / 'ops/lib'), str(f.lock)], capture_output=True, timeout=5)
                    self_test.assertNotEqual(child.returncode, 0)
                    self_test.assertEqual(f.phase(), 'DISPATCH_INTENT')
                    start()
                class ProbeProcess:
                    def __getattr__(self, name):
                        return getattr(process, name)
                    def start(self):
                        checked_start()
                return ProbeProcess()
        self_test = self
        with patch.object(model.multiprocessing, 'get_context', return_value=ProbeContext()):
            self.assertEqual(f.execute(), 'VERIFIED')

    def test_preflight_refuses_before_reservation(self):
        f = self.fixture()
        (f.root / model.LEDGER / 'reservations').mkdir()
        with self.assertRaises(reservation.Block):
            f.execute()
        (f.root / model.LEDGER / 'reservations').rmdir()
        for change in (dict(f.manifest, page_index=1), dict(f.manifest, categories_sha256='0'*64)):
            with self.assertRaises((reservation.Block, ValueError)):
                f.backend().execute(change, f.prepared)
        with self.assertRaises(reservation.Block):
            f.backend(executor='sha256:' + '0'*64).execute(f.manifest, f.prepared)
        f.prepared.write_bytes(b'drift')
        with self.assertRaises(reservation.Block):
            f.execute()
        self.assertFalse((f.root / model.RESERVATION).exists())
        self.assertEqual((f.root / 'public/catalog.json').read_bytes(), f.before)

    def test_failures_preserve_barrier_and_no_replay(self):
        for fault in ('BEFORE_COMMIT', 'AFTER_COMMIT'):
            with self.subTest(fault=fault):
                f = self.fixture()
                with self.assertRaises(reservation.Block):
                    f.execute(fault)
                self.assertEqual(f.phase(), 'DISPATCH_INTENT')
                self.assertEqual((f.root / 'public/catalog.json').read_bytes(), f.before if fault == 'BEFORE_COMMIT' else f.after)
                self.assertFalse((f.root / 'staging/termination.json').exists())
                with self.assertRaises((reservation.Block, ValueError, OSError)):
                    lifecycle.backup_snapshot(f.lock)
                with self.assertRaises((reservation.Block, ValueError, OSError)):
                    lifecycle.lifecycle(f.lock, 'archive', ID, pub.sha((f.root / 'public/catalog.json').read_bytes()))
                with self.assertRaises(reservation.Block):
                    with pub.ordinary_lock(f.lock, os.geteuid(), os.getegid()):
                        pass
                with self.assertRaises((reservation.Block, ValueError, OSError)):
                    f.execute()

    def test_termination_and_old_private_bytes_rechecked(self):
        for relative in ('staging/termination.json', f'originals/{ID}/source-2.png'):
            f = self.fixture()
            prepare = pub.prepare_sitemap
            def corrupt(*args):
                (f.root / relative).write_bytes(b'drift')
                return prepare(*args)
            with patch.object(pub, 'prepare_sitemap', side_effect=corrupt):
                with self.assertRaises((reservation.Block, ValueError)):
                    f.execute()
            self.assertEqual(f.phase(), 'LOCAL_VERIFIED')
            self.assertEqual((f.root / 'public/sitemap.xml').read_bytes(), f.prior)

    def confirm_admin(self, f):
        loader = SourceFileLoader('admin_execution_fixture', str(ROOT / 'ops/bin/coloring-pages-admin-publish'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        admin = importlib.util.module_from_spec(spec)
        loader.exec_module(admin)
        f.record['state'] = 'PREPARED'
        f.put(f.directory.relative_to(f.root) / 'request.json', writer.encoded(f.record))
        with ExitStack() as stack:
            for key, value in {'CONTENT': f.root, 'STATE': f.root / 'state/admin-publish', 'MEDIA': f.root / 'public/media',
                               'ORIGINALS': f.root / 'originals', 'CATALOG': f.root / 'public/catalog.json', 'PUBLISH_LOCK': f.lock}.items():
                stack.enter_context(patch.object(admin, key, value))
            stack.enter_context(patch.object(admin, 'active_job', return_value=None))
            stack.enter_context(patch.object(admin, 'archive_record_exists', return_value=False))
            stack.enter_context(patch.object(admin, 'owner_ids', return_value=(os.geteuid(), os.getegid())))
            stack.enter_context(patch.object(admin, 'load_catalog', return_value=([f.old], pub.sha(f.before))))
            self.assertIsNone(admin.replacement_backend())
            backend = f.backend()
            approval = {'activity_id': ID, 'page_index': f.index, 'prepared_sha256': f.manifest['prepared']['sha256']}
            with self.assertRaises(admin.Stop):
                admin.confirm_replacement(backend, TOKEN, pub.sha(f.before), dict(approval, page_index=2 if f.index == 1 else 1))
            result = admin.confirm_replacement(backend, TOKEN, pub.sha(f.before), approval)['state']
            self.assertEqual((f.root / 'public/catalog.json').read_bytes(), f.after)
            return result

    def test_admin_confirmation_calls_backend(self):
        f = self.fixture()
        self.assertEqual(self.confirm_admin(f), 'VERIFIED')

    def test_coordinated_lifecycle_backup_restore(self):
        for count, index, no_change in ((2, 1, False), (3, 2, False), (12, 12, False), (2, 1, True)):
            with self.subTest(count=count, index=index, no_change=no_change):
                f = self.fixture(count, index, no_change)
                self.assertEqual(self.confirm_admin(f), 'NO_CHANGE' if no_change else 'VERIFIED')
                before = lifecycle.backup_snapshot(f.lock)
                archived_sha = lifecycle.lifecycle(f.lock, 'archive', ID, pub.sha(f.after))
                archived = lifecycle.backup_snapshot(f.lock)
                self.assertEqual(writer.decode(archived[0][lifecycle.CAT][1]), [])
                for path, evidence in before[0].items():
                    if path != lifecycle.CAT:
                        self.assertEqual(archived[0][path], evidence)
                self.assertEqual(before[1], archived[1])
                with tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as name:
                    restored_root = Path(name)
                    shutil.copytree(f.root, restored_root, dirs_exist_ok=True)
                    restored_lock = restored_root / lifecycle.LOCK
                    self.assertTrue(lifecycle.verify_restored(restored_lock, archived))
                    self.assertEqual(lifecycle.lifecycle(restored_lock, 'restore', ID, archived_sha), pub.sha(f.after))
                    restored = lifecycle.backup_snapshot(restored_lock)
                    for path, evidence in before[0].items():
                        self.assertEqual(restored[0][path], evidence)
                    self.assertEqual(before[1], restored[1])
                    with self.assertRaises((reservation.Block, ValueError, OSError)):
                        lifecycle.lifecycle(restored_lock, 'archive', ID, pub.sha(f.after))
                self.assertEqual(lifecycle.lifecycle(f.lock, 'restore', ID, archived_sha), pub.sha(f.after))
                with self.assertRaises(reservation.Block):
                    lifecycle.lifecycle(f.lock, 'delete', ID, pub.sha(f.after))

    def test_retained_evidence_and_restore_drift_refused(self):
        f = self.fixture()
        self.assertEqual(self.confirm_admin(f), 'VERIFIED')
        expected = lifecycle.backup_snapshot(f.lock)
        cases = ('staging/plan.json', 'staging/confirmation.json', 'staging/worker-start.json',
                 'staging/worker-result.json', 'staging/termination.json', 'staging/prior.xml',
                 'staging/result-catalog.json', 'staging/sitemap-apply-receipt.json',
                 f'{model.ADMIN}/{TOKEN}/prepared.png', f'{model.ADMIN}/{TOKEN}/request.json',
                 f'{model.RESERVATION}/{TOKEN}/inventory.json', f'{model.RESERVATION}/{TOKEN}/5.json')
        for path in cases + ('staging/unknown.json',):
            with self.subTest(path=path), tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as name:
                other = Path(name)
                shutil.copytree(f.root, other, dirs_exist_ok=True)
                bad = other / path
                bad.write_bytes(b'drift')
                bad.chmod(0o600)
                lock = other / lifecycle.LOCK
                with self.assertRaises((reservation.Block, ValueError, OSError)):
                    lifecycle.verify_restored(lock, expected)
                with self.assertRaises((reservation.Block, ValueError, OSError)):
                    lifecycle.lifecycle(lock, 'archive', ID, pub.sha(f.after))
                self.assertEqual((other / lifecycle.CAT).read_bytes(), f.after)
        with tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as name:
            other = Path(name)
            shutil.copytree(f.root, other, dirs_exist_ok=True)
            (other / 'staging/plan.json').unlink()
            with self.assertRaises((reservation.Block, ValueError, OSError)):
                lifecycle.verify_restored(other / lifecycle.LOCK, expected)
        with tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as name:
            other = Path(name)
            shutil.copytree(f.root, other, dirs_exist_ok=True)
            (other / 'staging/plan.json').chmod(0o644)
            with self.assertRaises(reservation.Block):
                lifecycle.verify_restored(other / lifecycle.LOCK, expected)

    def test_unresolved_admin_result_and_maintenance_contention(self):
        unresolved = self.fixture()
        self.assertEqual(unresolved.execute(), 'VERIFIED')
        with self.assertRaises(reservation.Block):
            lifecycle.backup_snapshot(unresolved.lock)
        f = self.fixture()
        self.assertEqual(self.confirm_admin(f), 'VERIFIED')
        for lock in (lifecycle.MAINTENANCE_LOCK, lifecycle.BACKUP_LOCK, lifecycle.LOCK):
            process = subprocess.Popen([sys.executable, '-c',
                'import fcntl,sys; f=open(sys.argv[1],"r+b"); fcntl.flock(f,fcntl.LOCK_EX); print("locked",flush=True); sys.stdin.read()',
                str(f.root / lock)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(process.stdout.readline().strip(), 'locked')
                with self.assertRaises(BlockingIOError):
                    lifecycle.backup_snapshot(f.lock)
            finally:
                process.communicate(timeout=5)
        self.assertTrue(lifecycle.backup_snapshot(f.lock))


if __name__ == '__main__':
    unittest.main()
