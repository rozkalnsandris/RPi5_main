#!/usr/bin/env python3
"""Recovery of a published-but-unreleased replacement reservation."""
import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = SourceFileLoader('admin_recover', str(ROOT / 'ops/bin/coloring-pages-admin-publish'))
spec = importlib.util.spec_from_loader(loader.name, loader)
admin = importlib.util.module_from_spec(spec)
loader.exec_module(admin)

TOKEN = 'a' * 32
IDENT = {'sha256': 'b' * 64, 'size_bytes': 10}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RecoverTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.public = self.root / 'public'
        self.state = self.root / 'state/admin-publish'
        self.lock = self.root / 'state/drive-ingest/.lock'
        self.reservations = self.lock.parent / '.page-replacement-reservations'
        for path in (self.public, self.state / 'page-replacements' / TOKEN,
                     self.reservations / 'active'):
            path.mkdir(parents=True, mode=0o700)
        self.lock.touch(mode=0o600)
        for path in (self.state, self.state / 'page-replacements',
                     self.state / 'page-replacements' / TOKEN,
                     self.reservations, self.reservations / 'active'):
            path.chmod(0o700)
        self.catalog_raw = b'[]\n'
        self.sitemap_raw = b'<urlset/>\n'
        (self.public / 'catalog.json').write_bytes(self.catalog_raw)
        (self.public / 'sitemap.xml').write_bytes(self.sitemap_raw)
        record = {
            'request_id': TOKEN, 'activity_id': '0123456', 'page_index': 1,
            'catalog_sha256': 'c' * 64,
            'old_preview': '/media/0123456/preview-1-' + 'd' * 64 + '.webp',
            'state': 'DISPATCHING',
            'manifest': {
                'schema': 'replace-activity-page-v1', 'request_id': TOKEN,
                'activity_id': '0123456', 'page_index': 1,
                'catalog_sha256': 'c' * 64, 'categories_sha256': 'e' * 64,
                'topics_sha256': 'f' * 64,
                'old': {'master': IDENT, 'print': IDENT, 'preview': IDENT},
                'prepared': IDENT,
            },
        }
        req = self.state / 'page-replacements' / TOKEN / 'request.json'
        req.write_text(json.dumps(record))
        req.chmod(0o600)
        self.write_reservation('SITEMAP_READY')

    def tearDown(self):
        self.temp.cleanup()

    def write_reservation(self, phase, catalog_sha=None):
        current = {
            'schema': 'page-replacement-reservation-v1',
            'binding': {'request_id': TOKEN, 'activity_id': '0123456', 'page_index': 1},
            'phase': phase,
            'evidence': {
                'catalog_sha256': catalog_sha or sha(self.catalog_raw),
                'candidate_sitemap_sha256': sha(self.sitemap_raw),
            },
        }
        (self.reservations / 'active/current.json').write_text(json.dumps(current))

    def fake_backend(self):
        """Simulate backend chain completion: archive + terminal record."""
        test = self

        class Backend:
            def recover_published(self, token, fd):
                active = test.reservations / 'active'
                if active.exists():
                    active.rename(test.reservations / token)
                req = test.state / 'page-replacements' / token / 'request.json'
                record = json.loads(req.read_text())
                record['state'] = 'VERIFIED'
                req.write_text(json.dumps(record))
                return 'VERIFIED'

        return Backend()

    def recover(self):
        with patch.object(admin, 'STATE', self.state), \
                patch.object(admin, 'PUBLISH_LOCK', self.lock), \
                patch.object(admin, 'PUBLIC', self.public), \
                patch.object(admin, 'CATALOG', self.public / 'catalog.json'), \
                patch.object(admin, 'require_replacement_backend',
                             lambda: self.fake_backend()):
            return admin.recover_replacement(TOKEN)

    def test_recovers_published_replacement(self):
        result = self.recover()
        self.assertEqual(result['state'], 'VERIFIED')
        self.assertFalse((self.reservations / 'active').exists())
        self.assertTrue((self.reservations / TOKEN / 'current.json').exists())

    def test_refuses_unpublished_phase(self):
        self.write_reservation('RESERVED')
        with self.assertRaises(admin.ReplacementHTTP):
            self.recover()
        self.assertTrue((self.reservations / 'active').exists())

    def test_repairs_archived_incomplete_chain(self):
        # Old rename-only recovery: record already VERIFIED, reservation
        # archived at SITEMAP_READY without terminal records.
        req = self.state / 'page-replacements' / TOKEN / 'request.json'
        record = json.loads(req.read_text())
        record['state'] = 'VERIFIED'
        req.write_text(json.dumps(record))
        (self.reservations / 'active').rename(self.reservations / TOKEN)
        result = self.recover()
        self.assertEqual(result['state'], 'VERIFIED')
        self.assertTrue((self.reservations / TOKEN / 'current.json').exists())

    def test_refuses_catalog_mismatch(self):
        self.write_reservation('SITEMAP_READY', catalog_sha='0' * 64)
        with self.assertRaises(admin.ReplacementHTTP):
            self.recover()
        self.assertTrue((self.reservations / 'active').exists())


if __name__ == '__main__':
    unittest.main()
