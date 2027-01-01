"""Focused isolated tests for the Coloring Pages catalogue translations merger.

All files and locks are in TemporaryDirectory. Never touch LIVE RPi5 paths.
"""
from __future__ import annotations

import fcntl
import hashlib
import importlib.machinery
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "ops/bin/coloring-pages-catalog-translations"
VENDOR_PATH = ROOT / "ops/vendor/coloring-pages-english-titles.json"
loader = importlib.machinery.SourceFileLoader("coloring_catalog_translations", str(MODULE_PATH))
mod = loader.load_module()


def record(activity_id, **extra):
    item = {"id": activity_id, "title": "Malvorlage", "category": "tiere"}
    item.update(extra)
    return item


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
        self.titles_path = self.root / "english-titles.json"
        self.paths = mod.Paths(self.public / "catalog.json", self.titles_path, self.lock)
        self.uid = os.getuid()
        self.gid = os.getgid()
        self.records = [record("1234567"), record("7654321")]
        self.titles = {"1234567": "Colouring page"}
        self.write_catalogue()
        self.write_titles()

    def write_catalogue(self, records=None, raw=None):
        if raw is None:
            records = self.records if records is None else records
            raw = (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self.paths.catalog.write_bytes(raw)
        self.paths.catalog.chmod(0o644)

    def write_titles(self, titles=None, raw=None):
        if raw is None:
            titles = self.titles if titles is None else titles
            raw = (json.dumps(titles, ensure_ascii=False, indent=2, sort_keys=True)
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
            expected_catalog=expected_catalog,
            expected_titles=expected_titles,
            uid=self.uid, gid=self.gid,
            titles_uid=self.uid, titles_gid=self.gid, titles_mode=0o644,
        )

    def run_check(self, **kwargs):
        return self.operate(False, **kwargs)

    def run_apply(self, **kwargs):
        return self.operate(True, **kwargs)

    def catalogue_records(self):
        return json.loads(self.paths.catalog.read_text(encoding="utf-8"))

    # -- merge semantics -------------------------------------------------

    def test_adds_translations_as_last_key(self):
        result = self.run_check()
        self.assertEqual(result["result"], "CHECK_PASS")
        self.assertEqual(result["records"], 2)
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["removed"], 0)
        self.assertEqual(result["with_en_before"], 0)
        self.assertEqual(result["with_en_after"], 1)
        self.assertFalse(result["mutation_started"])
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        self.assertTrue(result["mutation_started"])
        first, second = self.catalogue_records()
        self.assertEqual(list(first)[-1], "translations")
        self.assertEqual(first["translations"], {"en": {"title": "Colouring page"}})
        self.assertNotIn("translations", second)
        self.assertFalse(self.paths.stage.exists())
        self.assertEqual(stat.S_IMODE(self.paths.catalog.stat().st_mode), 0o644)

    def test_updates_stale_english_title(self):
        stale = record("1234567", translations={"en": {"title": "Old title"}})
        self.write_catalogue([stale, record("7654321")])
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["updated"], 1)
        first = self.catalogue_records()[0]
        self.assertEqual(first["translations"]["en"], {"title": "Colouring page"})

    def test_removes_english_from_unlisted_records(self):
        only_en = record("7654321", translations={"en": {"title": "Dropped"}})
        mixed = record("2222222", translations={"de": {"title": "Behalten"},
                                                "en": {"title": "Dropped"}})
        self.write_catalogue([record("1234567"), only_en, mixed])
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["removed"], 2)
        _, second, third = self.catalogue_records()
        self.assertNotIn("translations", second)
        self.assertEqual(third["translations"], {"de": {"title": "Behalten"}})

    def test_preserves_other_languages_and_key_position(self):
        item = {"id": "1234567", "title": "Malvorlage",
                "translations": {"de": {"title": "Malvorlage"}},
                "category": "tiere"}
        self.write_catalogue([item])
        self.run_apply(expected_catalog=self.catalog_sha,
                       expected_titles=self.titles_sha)
        (first,) = self.catalogue_records()
        self.assertEqual(list(first), ["id", "title", "translations", "category"])
        self.assertEqual(list(first["translations"]), ["de", "en"])
        self.assertEqual(first["translations"]["de"], {"title": "Malvorlage"})
        self.assertEqual(first["translations"]["en"], {"title": "Colouring page"})

    def test_second_apply_is_noop(self):
        self.run_apply(expected_catalog=self.catalog_sha,
                       expected_titles=self.titles_sha)
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        self.assertFalse(result["mutation_started"])
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["removed"], 0)
        self.assertEqual(result["catalog_sha256_before"], result["catalog_sha256_after"])

    # -- byte identity and serialization ---------------------------------

    def test_noop_run_is_byte_identical(self):
        merged = [record("1234567"), record("7654321")]
        mod.merge(merged, self.titles)
        raw = mod.serialize(merged)
        self.write_catalogue(raw=raw)
        result = self.run_check()
        self.assertEqual(result["result"], "NO_CHANGE")
        self.assertEqual(result["catalog_sha256_before"], result["catalog_sha256_after"])
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        self.assertFalse(result["mutation_started"])
        self.assertEqual(self.paths.catalog.read_bytes(), raw)

    def test_serialization_matches_admin_style(self):
        german = record("1234567", title="Mädchen mit Übung")
        self.write_catalogue([german, record("7654321")])
        self.run_apply(expected_catalog=self.catalog_sha,
                       expected_titles=self.titles_sha)
        raw = self.paths.catalog.read_bytes()
        self.assertEqual(raw, mod.serialize(self.catalogue_records()))
        self.assertTrue(raw.endswith(b"\n"))
        self.assertIn("Mädchen mit Übung".encode("utf-8"), raw)
        self.assertNotIn(b"\\u00", raw)
        self.assertTrue(raw.startswith(b'[\n  {\n    "id": "1234567",\n'))

    def test_check_writes_nothing(self):
        before = self.paths.catalog.read_bytes()
        result = self.run_check()
        self.assertEqual(result["result"], "CHECK_PASS")
        self.assertEqual(self.paths.catalog.read_bytes(), before)
        self.assertFalse(self.paths.stage.exists())

    # -- validation failures ----------------------------------------------

    def test_unknown_titles_ids_are_skipped_and_reported(self):
        # Titles whose ID left the catalogue (archived/deleted page) warn
        # and skip instead of blocking the whole merge.
        self.write_titles({"1234567": "Colouring page", "9999999": "Ghost"})
        before = self.paths.catalog.read_bytes()
        result = self.run_check()
        self.assertEqual(result["result"], "CHECK_PASS")
        self.assertEqual(result["unknown_titles_skipped"], ["9999999"])
        self.assertEqual(self.paths.catalog.read_bytes(), before)
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        self.assertEqual(result["unknown_titles_skipped"], ["9999999"])
        records = self.catalogue_records()
        self.assertEqual(records[0]["translations"],
                         {"en": {"title": "Colouring page"}})
        self.assertNotIn("translations", records[1])

    def test_invalid_titles_fail(self):
        cases = {
            "empty title": {"1234567": ""},
            "padded title": {"1234567": " Colouring page"},
            "trailing space": {"1234567": "Colouring page "},
            "control character": {"1234567": "Bad\x01title"},
            "delete character": {"1234567": "Bad\x7ftitle"},
            "overlong title": {"1234567": "x" * 201},
            "non-string title": {"1234567": 42},
            "invalid id": {"Bad_ID": "Colouring page"},
            "overlong id": {"a" * 49: "Colouring page"},
        }
        for name, titles in cases.items():
            with self.subTest(name=name):
                self.write_titles(titles)
                with self.assertRaises(mod.Block):
                    self.run_check()
        self.write_titles(raw=b'["not", "an", "object"]\n')
        with self.assertRaises(mod.Block):
            self.run_check()

    def test_duplicate_catalogue_id_fails(self):
        self.write_catalogue([record("1234567"), record("1234567")])
        with self.assertRaises(mod.Block):
            self.run_check()

    def test_catalogue_translations_shape_fails(self):
        self.write_catalogue([record("1234567", translations=["en"])])
        with self.assertRaises(mod.Block):
            self.run_check()
        self.write_catalogue([record("1234567", translations={"en": "Title"})])
        with self.assertRaises(mod.Block):
            self.run_check()

    # -- apply guards -------------------------------------------------------

    def test_apply_requires_and_checks_hashes(self):
        with self.assertRaises(mod.Block):
            self.run_apply()
        with self.assertRaises(mod.Block):
            self.run_apply(expected_catalog="0" * 64,
                           expected_titles=self.titles_sha)
        with self.assertRaises(mod.Block):
            self.run_apply(expected_catalog=self.catalog_sha,
                           expected_titles="0" * 64)
        before = self.paths.catalog.read_bytes()
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_titles=self.titles_sha)
        self.assertEqual(result["result"], "APPLY_PASS")
        self.assertNotEqual(self.paths.catalog.read_bytes(), before)

    def test_stage_leftover_blocks_apply(self):
        self.paths.stage.write_bytes(b"leftover")
        with self.assertRaises(mod.Block):
            self.run_apply(expected_catalog=self.catalog_sha,
                           expected_titles=self.titles_sha)
        self.assertEqual(self.paths.stage.read_bytes(), b"leftover")

    def test_lock_busy_fails(self):
        fd = os.open(self.lock, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with self.assertRaises(mod.Block):
                self.run_check()
        finally:
            os.close(fd)

    # -- pinned data file ---------------------------------------------------

    def test_vendored_titles_data(self):
        # Since the publisher writes English titles into the catalogue at
        # import time, this vendored map is a frozen repair snapshot for
        # this merger, no longer a per-publish input: exact entry counts
        # are not pinned anymore. The snapshot must stay well-formed and
        # internally consistent (the three ID classes partition the map).
        titles = mod.parse_titles(VENDOR_PATH.read_bytes())
        numeric = [key for key in titles if re.fullmatch(r"[0-9]{7}", key)]
        pinned = [key for key in titles if key.startswith("cp-")]
        slugs = [key for key in titles
                 if key not in numeric and key not in pinned]
        self.assertEqual(len(titles),
                         len(numeric) + len(pinned) + len(slugs))
        self.assertTrue(numeric and pinned and slugs)
        for key in titles:
            self.assertTrue(mod.ID.fullmatch(key))
        self.assertEqual(titles["0054221"], "Boy waving")


if __name__ == "__main__":
    unittest.main()
