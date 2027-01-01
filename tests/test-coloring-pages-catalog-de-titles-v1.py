"""Focused isolated tests for the Coloring Pages catalogue DE title-fixes merger.

All files and locks are in TemporaryDirectory. Never touch LIVE RPi5 paths.
"""
from __future__ import annotations

import hashlib
import importlib.machinery
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "ops/bin/coloring-pages-catalog-de-titles"
VENDOR_PATH = ROOT / "ops/vendor/coloring-pages-de-title-fixes.json"
loader = importlib.machinery.SourceFileLoader("coloring_catalog_de_titles", str(MODULE_PATH))
mod = loader.load_module()

RESIDUAL_TOKENS = [
    "Schaeferhund", "Muellauto", "Grosse", "Grosser", "Schultuete", "Kuerbis",
    "Gelaendewagen", "Nachtwaechter", "Maerchenschloss", "Maedchen", "Blaetter",
    "Schildkroete", "Ueber", "kostuem", "Weihnachtsmuetze", "Wintermuetze",
    "Gloeckchen", "Zaehlen", "anhaenger", "Anhaenger", "Fuenf", "Ueben",
    "Marienkaefer", "Aepfel", "Adventskraenze", "Suessigkeiten", "muetzen",
    "Strumpfe", "Schneemaenner", "haeuser", "Plaetzchen", "Zaehlaufgabe",
    "Herbstbaeume", "Giesskanne", "stuecke", "Fruehling", "kueken", "Kueken",
    "Osterhuete", "Laemmchen", "Baer",
]


def record(activity_id, title="Malvorlage", **extra):
    item = {"id": activity_id, "title": title, "category": "tiere"}
    item.update(extra)
    return item


class DataFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixes = json.loads(VENDOR_PATH.read_text(encoding="utf-8"))

    def test_entry_count_and_shape(self):
        self.assertEqual(len(self.fixes), 114)
        parsed = mod.parse_titles(VENDOR_PATH.read_bytes())
        self.assertEqual(len(parsed), 114)

    def test_faultier_entries_exact(self):
        self.assertEqual(self.fixes["7449265"],
                         {"expected_old": "Faultier",
                          "new": "Faultier hängt an einem Ast"})
        self.assertEqual(self.fixes["3822214"],
                         {"expected_old": "Faultier",
                          "new": "Kleines Faultier an einem Ast"})

    def test_no_residual_transliteration_in_new_titles(self):
        for activity_id, fix in self.fixes.items():
            for token in RESIDUAL_TOKENS:
                self.assertNotIn(token, fix["new"],
                                 f"{activity_id} still contains {token}")
            self.assertNotEqual(fix["expected_old"], fix["new"])


class MergerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.public = self.root / "public"
        self.public.mkdir()
        self.public.chmod(0o755)
        self.ingest = self.root / "state/drive-ingest"
        self.ingest.mkdir(parents=True)
        self.ingest.chmod(0o755)
        self.lock = self.ingest / ".lock"
        self.lock.touch()
        self.lock.chmod(0o600)
        self.titles_path = self.root / "de-title-fixes.json"
        self.paths = mod.Paths(self.public / "catalog.json", self.titles_path, self.lock)
        self.uid = os.getuid()
        self.gid = os.getgid()
        self.records = [record("1468005", "Deutscher Schaeferhund"),
                        record("7654321", "Unberührt")]
        self.fixes = {"1468005": {"expected_old": "Deutscher Schaeferhund",
                                  "new": "Deutscher Schäferhund"}}
        self.write_catalogue()
        self.write_fixes()

    def write_catalogue(self, records=None):
        records = self.records if records is None else records
        raw = (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self.paths.catalog.write_bytes(raw)
        self.paths.catalog.chmod(0o644)

    def write_fixes(self, fixes=None):
        fixes = self.fixes if fixes is None else fixes
        raw = (json.dumps(fixes, ensure_ascii=False, indent=2, sort_keys=True)
               + "\n").encode("utf-8")
        self.titles_path.write_bytes(raw)
        self.titles_path.chmod(0o644)

    @property
    def catalog_sha(self):
        return hashlib.sha256(self.paths.catalog.read_bytes()).hexdigest()

    @property
    def titles_sha(self):
        return hashlib.sha256(self.titles_path.read_bytes()).hexdigest()

    def operate(self, apply, expected_catalog=None, expected_titles=None):
        return mod.process(
            self.paths, apply=apply,
            expected_catalog=expected_catalog, expected_titles=expected_titles,
            uid=self.uid, gid=self.gid,
            titles_uid=self.uid, titles_gid=self.gid, titles_mode=0o644)

    def test_check_reports_change_without_writing(self):
        before = self.paths.catalog.read_bytes()
        result = self.operate(False, self.catalog_sha, self.titles_sha)
        self.assertEqual(result["result"], "CHECK_PASS")
        self.assertEqual(result["changed"], 1)
        self.assertEqual(result["already"], 0)
        self.assertEqual(self.paths.catalog.read_bytes(), before)

    def test_apply_sets_only_targeted_title(self):
        result = self.operate(True, self.catalog_sha, self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        records = json.loads(self.paths.catalog.read_text(encoding="utf-8"))
        self.assertEqual(records[0]["title"], "Deutscher Schäferhund")
        self.assertEqual(records[1]["title"], "Unberührt")

    def test_second_apply_is_byte_identical_noop(self):
        self.operate(True, self.catalog_sha, self.titles_sha)
        before = self.paths.catalog.read_bytes()
        result = self.operate(True, self.catalog_sha, self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        self.assertEqual(result["changed"], 0)
        self.assertEqual(result["already"], 1)
        self.assertEqual(self.paths.catalog.read_bytes(), before)

    def test_title_drift_blocks(self):
        self.write_catalogue([record("1468005", "Ganz Anderer Titel"),
                              record("7654321", "Unberührt")])
        with self.assertRaises(mod.Block):
            self.operate(False, self.catalog_sha, self.titles_sha)

    def test_unknown_id_blocks(self):
        self.write_fixes({"9999999": {"expected_old": "Alt", "new": "Neu"}})
        with self.assertRaises(mod.Block):
            self.operate(False, self.catalog_sha, self.titles_sha)

    def test_noop_fix_entry_rejected(self):
        with self.assertRaises(mod.Block):
            mod.parse_titles(b'{"1468005": {"expected_old": "Alt", "new": "Alt"}}')


if __name__ == "__main__":
    unittest.main()
