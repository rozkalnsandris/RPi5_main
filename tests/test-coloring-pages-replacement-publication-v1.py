import copy
import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))
import coloring_pages_replacement_publication_v1 as publication
from coloring_pages_replacement_reservation_v1 import Block, PARTICIPANTS, digest_record, locked_store

ACTIVITY = '0123456'


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def activity(count, index=None):
    media = {}
    def pointer(role, n):
        stem = role if role == 'thumb' else f'{role}-{n}'
        ext = 'png' if role == 'print' else 'webp'
        changed = n == index
        raw = (stem + ('-changed' if changed else '-original')).encode()
        digest = '-' + publication.sha(raw) if changed else ''
        url = f'/media/{ACTIVITY}/{stem}{digest}.{ext}'
        media[url] = raw
        return url
    pages = [{'print': pointer('print', n), 'preview': pointer('preview', n)} for n in range(1, count+1)]
    entry = {'id': ACTIVITY, 'title': 'Fixture', 'pages': pages, **pages[0], 'thumb': pointer('thumb', 1), 'category': 'lernen'}
    return [entry, {'id': 'legacy', 'title': 'Other', 'print': '/media/legacy/print.png', 'preview': '/media/legacy/preview.webp', 'thumb': '/media/legacy/thumb.webp'}], media


class PureTests(unittest.TestCase):
    def test_exact_delta(self):
        for count, index in ((2, 1), (3, 2), (12, 12)):
            with self.subTest(count=count, index=index):
                old, _ = activity(count)
                new, _ = activity(count, index)
                old_raw, new_raw = encoded(old), encoded(new)
                binding = {'activity_id': ACTIVITY, 'page_index': index, 'catalog_sha256': publication.sha(old_raw)}
                local = {'outcome': 'COMMITTED', 'catalog_sha256': publication.sha(new_raw)}
                old_paths, new_paths, entry = publication.catalog_delta(old_raw, new_raw, binding, local)
                self.assertEqual(len(old_paths), 2*count+1)
                self.assertEqual(len(set(new_paths) - set(old_paths)), 3 if index == 1 else 2)
                self.assertEqual(entry, new[0])
                for mutate in ('metadata', 'other', 'order', 'alias'):
                    bad = copy.deepcopy(new)
                    if mutate == 'metadata': bad[0]['title'] = 'wrong'
                    if mutate == 'other': bad[1]['title'] = 'wrong'
                    if mutate == 'order': bad[0]['pages'].reverse()
                    if mutate == 'alias': bad[0]['preview'] = '/wrong'
                    raw = encoded(bad)
                    with self.assertRaises(Block):
                        publication.catalog_delta(old_raw, raw, binding, dict(local, catalog_sha256=publication.sha(raw)))

    def test_wrong_version_and_duplicate(self):
        old, _ = activity(3)
        new, _ = activity(3, 2)
        new[0]['pages'][1]['preview'] = old[0]['pages'][1]['preview']
        raw = encoded(new)
        with self.assertRaises(Block):
            publication.catalog_delta(encoded(old), raw, {'activity_id': ACTIVITY, 'page_index': 2, 'catalog_sha256': publication.sha(encoded(old))}, {'outcome': 'COMMITTED', 'catalog_sha256': publication.sha(raw)})
        with self.assertRaises(Block):
            publication.parse_catalog(b'[{"id":"a","id":"b"}]')

    def test_fixture_lock(self):
        with tempfile.TemporaryDirectory(prefix=publication.FIXTURE_PREFIX) as temp:
            lock = Path(temp) / 'state/drive-ingest/.lock'
            lock.parent.mkdir(parents=True)
            lock.touch(mode=0o600)
            with publication.ordinary_lock(lock, os.geteuid(), os.getegid()):
                code = 'import fcntl,sys; f=open(sys.argv[1],"r+b"); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)'
                child = subprocess.run([sys.executable, '-c', code, str(lock)], capture_output=True, timeout=5)
                self.assertNotEqual(child.returncode, 0)
            lock.rename(lock.with_name('old'))
            lock.symlink_to(lock.with_name('old'))
            with self.assertRaises(Block):
                with publication.ordinary_lock(lock, os.geteuid(), os.getegid()): pass
        with self.assertRaises(Block):
            publication.fixture_root_for_lock('/srv/coloring-pages-content/state/drive-ingest/.lock')


    def test_write_once_mode(self):
        old = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as name:
                root = Path(name)
                publication.write_once(root / 'private', b'a')
                publication.write_once(root / 'public', b'b', 0o644)
                self.assertEqual((root / 'private').stat().st_mode & 0o777, 0o600)
                self.assertEqual((root / 'public').stat().st_mode & 0o777, 0o644)
        finally:
            os.umask(old)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.sitemap = importlib.import_module('coloring_pages_sitemap_candidate_v1')
        self.drive = importlib.import_module('coloring_pages_drive_ingest_candidate_v1')
        self.temp = tempfile.TemporaryDirectory(prefix=publication.FIXTURE_PREFIX)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.lock = self.root / 'state/drive-ingest/.lock'
        self.lock.parent.mkdir(parents=True)
        self.lock.touch(mode=0o600)
        self.uid, self.gid = os.geteuid(), os.getegid()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def initialize(self, count=3, index=2, no_change=False):
        old, old_media = activity(count)
        new, new_media = activity(count, None if no_change else index)
        old_raw, new_raw = encoded(old), encoded(new)
        self.write('staging/old-catalog.json', old_raw)
        self.write('public/catalog.json', new_raw)
        manifest = b'{"fixture":true}'
        self.write('staging/manifest.json', manifest)
        for url, data in (old_media | new_media).items():
            self.write('public' + url, data)
        generator = (ROOT / 'ops/lib/coloring_pages_sitemap_generator_candidate_v1.py').read_bytes()
        gen = self.write('staging/generator.py', generator)
        prior = self.sitemap.invoke_generator(gen, self.root / 'staging/old-catalog.json', publication.sha(old_raw))
        xml = self.sitemap.invoke_generator(gen, self.root / 'public/catalog.json', publication.sha(new_raw))
        self.write('public/sitemap.xml', prior)
        self.write('staging/candidate.xml', xml)
        inventory = {name: {'status': status, 'evidence_sha256': 'f'*64} for name, status in PARTICIPANTS.items()}
        self.binding = dict(request_id='1'*32, manifest_sha256=publication.sha(manifest), catalog_sha256=publication.sha(old_raw), activity_id=ACTIVITY, page_index=index, prepared_sha256='4'*64, prepared_bytes=100, executor_digest='sha256:'+'5'*64, inventory_sha256=digest_record(inventory))
        self.plan = dict(request_id=self.binding['request_id'], manifest_sha256=self.binding['manifest_sha256'], prior_sitemap_sha256=publication.sha(prior), candidate_sitemap_sha256=publication.sha(xml), generator_sha256=publication.sha(generator), sitemap_executor_sha256=publication.sha(Path(self.sitemap.__file__).read_bytes()), old_media={url: publication.fixture_identity(data) for url, data in old_media.items()})
        with locked_store(self.lock, self.uid, self.gid) as store:
            store.reserve(self.binding, inventory)
            store.advance(self.binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256': publication.sha(publication.canonical(self.plan))})
            store.advance(self.binding, 'DISPATCH_INTENT', 'LOCAL_VERIFIED', dict(outcome='NO_CHANGE' if no_change else 'COMMITTED', catalog_sha256=publication.sha(new_raw), writer_receipt_sha256='7'*64, termination_sha256='8'*64))
        self.capture = dict(request_id=self.binding['request_id'], catalog_sha256=publication.sha(new_raw), sitemap_sha256=publication.sha(xml), responses={url: {'status': 200, 'body': data} for url, data in {'/catalog.json': new_raw, '/sitemap.xml': xml, **old_media, **new_media}.items()}, orders={'detail': [page['preview'] for page in new[0]['pages']], 'print': [page['print'] for page in new[0]['pages']], 'zip': [page['print'] for page in new[0]['pages']]})
        return prior, xml

    def test_ordinary_candidates_exclude_active(self):
        with patch.object(self.drive, 'LOCK_PATH', self.lock), patch.object(self.drive, 'operator_ids', return_value=(self.uid, self.gid)):
            with self.drive.acquire_lock(): pass
            with self.sitemap.locked(self.lock, self.uid, self.gid): pass
            self.initialize()
            for call in (lambda: self.drive.acquire_lock(), lambda: self.sitemap.locked(self.lock, self.uid, self.gid)):
                with self.assertRaises(RuntimeError):
                    with call(): pass
            code = 'import sys,os; sys.path.insert(0,sys.argv[1]); from coloring_pages_replacement_publication_v1 import ordinary_lock; ordinary_lock(sys.argv[2],os.geteuid(),os.getegid()).__enter__()'
            child = subprocess.run([sys.executable, '-c', code, str(ROOT / 'ops/lib'), str(self.lock)], capture_output=True, timeout=5)
            self.assertNotEqual(child.returncode, 0)
            with locked_store(self.lock, self.uid, self.gid) as store:
                self.assertEqual(store.load()['phase'], 'LOCAL_VERIFIED')

    def test_ordinary_sitemap_candidate(self):
        catalog, _ = activity(3)
        raw = encoded(catalog)
        self.write('public/catalog.json', raw)
        gen = self.write('staging/generator.py', (ROOT / 'ops/lib/coloring_pages_sitemap_generator_candidate_v1.py').read_bytes())
        gen.chmod(0o444)
        prior = self.write('public/sitemap.xml', b'old fixture XML')
        paths = self.sitemap.Paths(self.root / 'public', self.lock, gen)
        checked = self.sitemap.process(paths, apply=False, uid=self.uid, gid=self.gid, generator_uid=self.uid, generator_gid=self.gid)
        self.assertEqual(checked['result'], 'CHECK_PASS')
        self.assertEqual(prior.read_bytes(), b'old fixture XML')
        verified = []
        applied = self.sitemap.process(paths, apply=True, expected_catalog=checked['catalog_sha256'], expected_prior=checked['previous_sha256'], uid=self.uid, gid=self.gid, generator_uid=self.uid, generator_gid=self.gid, verify_http=verified.append)
        self.assertEqual(applied['result'], 'PUBLISH_PASS')
        self.assertEqual(verified, [prior.read_bytes()])
        self.assertEqual(publication.sha(prior.read_bytes()), checked['sitemap_sha256'])

    def test_full_fixture(self):
        prior, xml = self.initialize(12, 12)
        publication.prepare_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        self.assertEqual((self.root / 'public/sitemap.xml').read_bytes(), prior)
        publication.apply_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        self.assertEqual((self.root / 'public/sitemap.xml').read_bytes(), xml)
        with self.assertRaises(Block):
            publication.apply_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        publication.record_public(self.lock, self.binding, self.plan, self.sitemap, self.capture)
        publication.release_verified(self.lock, self.binding, self.plan, self.sitemap, self.capture)
        with publication.ordinary_lock(self.lock, self.uid, self.gid): pass
        with self.assertRaises((Block, OSError)):
            publication.record_public(self.lock, self.binding, self.plan, self.sitemap, self.capture)

    def test_no_change(self):
        prior, xml = self.initialize(2, 1, no_change=True)
        self.assertEqual(prior, xml)
        path = self.root / 'public/sitemap.xml'
        inode = path.stat().st_ino
        publication.prepare_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        publication.apply_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        self.assertEqual(path.stat().st_ino, inode)
        publication.record_public(self.lock, self.binding, self.plan, self.sitemap, self.capture)
        publication.release_verified(self.lock, self.binding, self.plan, self.sitemap, self.capture)

    def test_pin_manifest_and_catalog_drift(self):
        self.initialize()
        for key in ('generator_sha256', 'sitemap_executor_sha256', 'prior_sitemap_sha256', 'candidate_sitemap_sha256'):
            with self.assertRaises(Block):
                publication.prepare_sitemap(self.lock, self.binding, dict(self.plan, **{key: '0'*64}), self.sitemap)
        self.write('public/catalog.json', b'[]')
        with self.assertRaises(Block):
            publication.prepare_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        with locked_store(self.lock, self.uid, self.gid) as store:
            self.assertEqual(store.load()['phase'], 'LOCAL_VERIFIED')

    def test_sitemap_drift_blocks_replay(self):
        prior, _ = self.initialize(2, 1)
        publication.prepare_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        self.write('public/sitemap.xml', b'drift')
        with self.assertRaises(Block):
            publication.apply_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        self.write('public/sitemap.xml', prior)
        with self.assertRaises(Block):
            publication.apply_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        with self.assertRaises((Block, OSError)):
            publication.record_public(self.lock, self.binding, self.plan, self.sitemap, self.capture)
        with locked_store(self.lock, self.uid, self.gid) as store:
            self.assertEqual(store.load()['phase'], 'SITEMAP_READY')

    def test_http_and_terminal_drift(self):
        self.initialize(2, 1)
        publication.prepare_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        publication.apply_sitemap(self.lock, self.binding, self.plan, self.sitemap)
        for field in ('request_id', 'catalog_sha256', 'sitemap_sha256'):
            with self.assertRaises(Block):
                publication.record_public(self.lock, self.binding, self.plan, self.sitemap, dict(self.capture, **{field: 'wrong'}))
        bad = copy.deepcopy(self.capture)
        bad['responses'].pop('/catalog.json')
        with self.assertRaises(Block):
            publication.record_public(self.lock, self.binding, self.plan, self.sitemap, bad)
        bad = copy.deepcopy(self.capture)
        bad['responses']['/sitemap.xml']['status'] = 503
        with self.assertRaises(Block):
            publication.record_public(self.lock, self.binding, self.plan, self.sitemap, bad)
        bad = copy.deepcopy(self.capture)
        bad['orders']['zip'].reverse()
        with self.assertRaises(Block):
            publication.record_public(self.lock, self.binding, self.plan, self.sitemap, bad)
        publication.record_public(self.lock, self.binding, self.plan, self.sitemap, self.capture)
        self.write('public/media/0123456/print-2.png', b'old bytes changed')
        with self.assertRaises(Block):
            publication.release_verified(self.lock, self.binding, self.plan, self.sitemap, self.capture)
        with locked_store(self.lock, self.uid, self.gid) as store:
            self.assertEqual(store.load()['phase'], 'PUBLIC_VERIFIED')

    def test_source_pins_and_disabled_cli(self):
        source = Path(self.drive.__file__).read_text(encoding='utf-8')
        self.assertNotIn('hashlib.sha1(', source)
        self.assertFalse(hasattr(self.drive, '_trusted_git_blob'))
        self.assertFalse(hasattr(self.drive, 'refresh_sitemap_after_new_ingest'))
        for path, digest in [('ops/bin/coloring-pages-drive-ingest', '2f823ce710c6afb4f497cf5e79568d4d634fd9b5'), ('ops/bin/coloring-pages-sitemap-publish', '1a02abec2de92c8f05e66d0a5cae73c0a9939def'), ('ops/vendor/coloring-pages-sitemap', '5114f6b9a5d4f68ced3b22ed0887a433344b7eb0'), ('ops/lib/coloring_pages_sitemap_generator_candidate_v1.py', publication.CANDIDATE_GENERATOR_BLOB)]:
            raw = (ROOT / path).read_bytes()
            self.assertEqual(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(), digest)
        for module in (self.drive, self.sitemap):
            run = subprocess.run([sys.executable, module.__file__], capture_output=True, timeout=5)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(b'candidate', run.stderr.lower())


if __name__ == '__main__':
    unittest.main()
