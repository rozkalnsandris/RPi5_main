#!/usr/bin/env python3
"""One-press classification apply: validation, backup, idempotence."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = SourceFileLoader('admin_classification_apply',
                          str(ROOT / 'ops/bin/coloring-pages-admin-publish'))
spec = importlib.util.spec_from_loader(loader.name, loader)
admin = importlib.util.module_from_spec(spec)
loader.exec_module(admin)

CAT_SHA, TOP_SHA, LINK_SHA = 'c' * 64, 'd' * 64, 'e' * 64
REGISTRY = {
    'category_schema': admin.MANAGED_SCHEMA,
    'topic_schema': admin.TOPICS_SCHEMA,
    'category_sha256': CAT_SHA,
    'topic_sha256': TOP_SHA,
    'categories': {'tiere': {'id': 'tiere', 'label': 'Tiere'},
                   'lernen': {'id': 'lernen', 'label': 'Lernen'}},
    'topics': {'bauernhof': {'id': 'bauernhof', 'label': 'Bauernhof', 'kind': 'evergreen'},
               'zahlen': {'id': 'zahlen', 'label': 'Zahlen', 'kind': 'evergreen'}},
}
LINKS = [{'category': 'tiere', 'topic': 'bauernhof'},
         {'category': 'lernen', 'topic': 'zahlen'}]


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.catalog_path = root / 'catalog.json'
        self.state = root / 'state'
        self.state.mkdir(mode=0o700)
        entries = [
            {'id': '0000001', 'title': 'Schweinefamilie', 'category': 'tiere',
             'categories': ['tiere'], 'topics': [], 'age': '3-6', 'difficulty': 'easy'},
            {'id': '0000002', 'title': 'Zahlen', 'category': 'tiere',
             'topics': [], 'age': '3-6', 'difficulty': 'easy'},
        ]
        self.catalog_path.write_text(json.dumps(entries, indent=2) + '\n')
        self.sha = hashlib.sha256(self.catalog_path.read_bytes()).hexdigest()
        patches = [
            patch.object(admin, 'CATALOG', self.catalog_path),
            patch.object(admin, 'STATE', self.state),
            patch.object(admin, 'managed_snapshot',
                         return_value={'enabled': True, 'registry_sha256': CAT_SHA}),
            patch.object(admin, 'topics_snapshot',
                         return_value={'enabled': True, 'registry_sha256': TOP_SHA}),
            patch.object(admin, 'links_snapshot',
                         return_value={'enabled': True, 'registry_sha256': LINK_SHA,
                                       'category_sha256': CAT_SHA,
                                       'topic_sha256': TOP_SHA, 'links': LINKS}),
            patch.object(admin, 'load_taxonomy', return_value=REGISTRY),
            patch.object(admin, 'read_links',
                         return_value=({'links': LINKS}, LINK_SHA)),
            patch.object(admin, 'audit', return_value=None),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def tearDown(self):
        self.temp.cleanup()

    def raw(self, changes, sha=None):
        return {'catalog_sha256': sha or self.sha, 'category_sha256': CAT_SHA,
                'topic_sha256': TOP_SHA, 'links_sha256': LINK_SHA,
                'changes': changes}

    def test_apply_adds_topic_and_category_with_backup(self):
        result = admin.apply_classification_changes(self.raw([
            {'id': '0000001', 'categories': ['tiere'], 'topics': ['bauernhof']},
            {'id': '0000002', 'categories': ['tiere', 'lernen'], 'topics': ['zahlen']},
        ]), self.sha)
        self.assertEqual(result['changed'], 2)
        self.assertEqual(result['filled_missing_topic'], 2)
        self.assertEqual(result['added_category'], 1)
        saved = json.loads(self.catalog_path.read_text())
        self.assertEqual(saved[0]['topics'], ['bauernhof'])
        self.assertEqual(saved[1]['categories'], ['tiere', 'lernen'])
        self.assertEqual(saved[1]['category'], 'tiere')
        backup = self.state / 'classification-backups' / result['backup']
        self.assertTrue(backup.exists())
        self.assertEqual(json.loads(backup.read_text())[0]['topics'], [])

    def test_stale_catalog_hash_rejected(self):
        result = admin.apply_classification_changes(
            self.raw([], sha='0' * 64), '0' * 64)
        self.assertIsNone(result)

    def test_stale_taxonomy_hash_rejected(self):
        raw = self.raw([])
        raw['topic_sha256'] = 'f' * 64
        self.assertIsNone(admin.apply_classification_changes(raw, self.sha))

    def test_invalid_topic_rejected(self):
        with self.assertRaises(admin.Stop):
            admin.apply_classification_changes(self.raw([
                {'id': '0000001', 'categories': ['tiere'], 'topics': ['nope']},
            ]), self.sha)

    def test_unlinked_topic_rejected(self):
        with self.assertRaises(admin.Stop):
            admin.apply_classification_changes(self.raw([
                {'id': '0000001', 'categories': ['tiere'], 'topics': ['zahlen']},
            ]), self.sha)

    def test_removal_or_primary_change_rejected(self):
        with self.assertRaises(admin.Stop):
            admin.apply_classification_changes(self.raw([
                {'id': '0000002', 'categories': ['lernen'], 'topics': ['zahlen']},
            ]), self.sha)

    def test_approve_single_saves_manual_removal_and_logs(self):
        # Seed an existing topic, then approve a card that removes it.
        entries = json.loads(self.catalog_path.read_text())
        entries[0]['topics'] = ['bauernhof']
        entries[0]['categories'] = ['tiere', 'lernen']
        self.catalog_path.write_text(json.dumps(entries, indent=2) + '\n')
        self.sha = hashlib.sha256(self.catalog_path.read_bytes()).hexdigest()
        raw = self.raw([{'id': '0000001', 'categories': ['lernen'],
                         'topics': ['zahlen']}])
        raw['source'] = 'approve-single'
        result = admin.apply_classification_changes(raw, self.sha)
        self.assertEqual(result['changed'], 1)
        self.assertEqual(result['source'], 'approve-single')
        saved = json.loads(self.catalog_path.read_text())
        self.assertEqual(saved[0]['categories'], ['lernen'])
        self.assertEqual(saved[0]['category'], 'lernen')
        self.assertEqual(saved[0]['topics'], ['zahlen'])
        log = (self.state / 'classification-changes.log').read_text().strip().splitlines()
        self.assertEqual(len(log), 1)
        line = json.loads(log[0])
        self.assertEqual(line['source'], 'approve-single')
        self.assertEqual(line['id'], '0000001')
        self.assertEqual(line['title'], 'Schweinefamilie')
        self.assertEqual(line['before'], {'categories': ['tiere', 'lernen'],
                                           'topics': ['bauernhof']})
        self.assertEqual(line['after'], {'categories': ['lernen'], 'topics': ['zahlen']})
        self.assertEqual(line['removed_topics'], ['bauernhof'])
        self.assertEqual(line['added_topics'], ['zahlen'])
        self.assertEqual(line['backup'], result['backup'])
        self.assertIn('ts', line)

    def test_apply_all_logs_per_page(self):
        result = admin.apply_classification_changes(self.raw([
            {'id': '0000001', 'categories': ['tiere'], 'topics': ['bauernhof']},
        ]), self.sha)
        log = (self.state / 'classification-changes.log').read_text().strip().splitlines()
        self.assertEqual(len(log), 1)
        self.assertEqual(json.loads(log[0])['source'], 'apply-all')
        self.assertEqual(result['log'], 'classification-changes.log')

    def test_invalid_source_rejected(self):
        raw = self.raw([])
        raw['source'] = 'whatever'
        with self.assertRaises(admin.Stop):
            admin.apply_classification_changes(raw, self.sha)

    def test_idempotent_no_change(self):
        change = [{'id': '0000001', 'categories': ['tiere'], 'topics': ['bauernhof']}]
        first = admin.apply_classification_changes(self.raw(change), self.sha)
        second = admin.apply_classification_changes(
            self.raw(change, sha=first['catalog_sha256']), first['catalog_sha256'])
        self.assertEqual(second['status'], 'unchanged')
        self.assertEqual(second['changed'], 0)
        self.assertEqual(second['unchanged'], 1)


if __name__ == '__main__':
    unittest.main()
