"""Focused isolated tests for the source-only Coloring Pages sitemap publisher.

All files and locks are in TemporaryDirectory. Never touch LIVE RPi5 paths.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import importlib.machinery
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "ops/bin/coloring-pages-sitemap-publish"
VENDOR_PATH = ROOT / "ops/vendor/coloring-pages-sitemap"
loader = importlib.machinery.SourceFileLoader("coloring_sitemap_operator", str(MODULE_PATH))
mod = loader.load_module()


def record(activity_id):
    path = "/media/" + activity_id
    return {
        "id": activity_id,
        "title": "Malvorlage",
        "thumb": path + "/thumb.webp",
        "preview": path + "/preview.webp",
        "print": path + "/print.png",
    }


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.public = self.root / "public"
        self.public.mkdir()
        self.ingest = self.root / "state/drive-ingest"
        self.ingest.mkdir(parents=True)
        self.lock = self.ingest / ".lock"
        self.lock.touch()
        self.lock.chmod(0o600)
        self.generator = self.root / "trusted-generator"
        shutil.copyfile(VENDOR_PATH, self.generator)
        self.generator.chmod(0o644)
        self.paths = mod.Paths(self.public, self.lock, self.generator)
        self.uid = os.getuid()
        self.gid = os.getgid()
        self.records = [record("1234567"), record("7654321")]
        self.write_catalogue()

    def write_catalogue(self, records=None):
        self.records = self.records if records is None else records
        self.paths.catalog.write_text(json.dumps(self.records), encoding="utf-8")
        self.paths.catalog.chmod(0o644)

    @property
    def catalog_sha(self):
        return hashlib.sha256(self.paths.catalog.read_bytes()).hexdigest()

    def run_check(self, **kwargs):
        return self.operate(False, **kwargs)

    def run_apply(self, **kwargs):
        return self.operate(True, **kwargs)

    def operate(self, apply, expected_catalog=None, expected_prior=None, verify_http=None):
        return mod.process(
            self.paths, apply=apply,
            expected_catalog=expected_catalog,
            expected_prior=expected_prior,
            uid=self.uid, gid=self.gid,
            generator_uid=self.uid, generator_gid=self.gid,
            generator_mode=0o644,
            verify_http=(lambda _: None) if verify_http is None else verify_http,
        )

    def test_pinned_vendor_blob_is_exact_upstream(self):
        data = VENDOR_PATH.read_bytes()
        self.assertEqual(mod.generator_blob(data), mod.GENERATOR_GIT_BLOB)
        self.assertEqual(mod.GENERATOR_GIT_BLOB,
                         "8440272cf5c8e152ec7ebc0131a82db13a61ea83")

    def test_read_only_preflight_creates_nothing(self):
        result = self.run_check()
        self.assertEqual(result["result"], "CHECK_PASS")
        self.assertEqual(result["urls"], 102)
        self.assertEqual(result["previous_sha256"], "absent")
        self.assertFalse(result["mutation_started"])
        self.assertFalse(self.paths.sitemap.exists())
        self.assertFalse(self.paths.stage.exists())

    def test_exact_apply_generates_and_verifies_immutable_xml(self):
        called = []
        result = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_prior="absent", verify_http=called.append)
        self.assertEqual(result["result"], "PUBLISH_PASS")
        self.assertEqual(result["urls"], 102)
        self.assertTrue(result["mutation_started"])
        self.assertEqual(called, [self.paths.sitemap.read_bytes()])
        self.assertEqual(stat.S_IMODE(self.paths.sitemap.stat().st_mode), 0o644)
        self.assertFalse(self.paths.stage.exists())
        self.assertIn(b"<urlset", self.paths.sitemap.read_bytes())
        self.assertIn(b"https://ausmalwiese.de/detail.html?id=1234567", self.paths.sitemap.read_bytes())
        for route in (b"tiere", b"fahrzeuge", b"alphabet", b"lernen", b"figuren", b"jahreszeiten", b"essen-natur"):
            self.assertIn(b"https://ausmalwiese.de/" + route, self.paths.sitemap.read_bytes())
        self.assertIn(b"https://ausmalwiese.de/herbst", self.paths.sitemap.read_bytes())
        self.assertIn(b"https://ausmalwiese.de/kalender.html", self.paths.sitemap.read_bytes())
        self.assertNotIn(b"coloring.rozkalns.net", self.paths.sitemap.read_bytes())

    def test_ordered_canonical_static_and_detail_urls(self):
        self.write_catalogue([record("7654321"), record("abc-legacy"), record("1234567")])
        xml = mod.invoke_generator(self.generator, self.paths.catalog, self.catalog_sha)
        origin = "https://ausmalwiese.de"
        expected = [origin + path for path in (
            "/", "/kita", "/tiere", "/fahrzeuge", "/alphabet", "/lernen",
            "/figuren", "/jahreszeiten", "/essen-natur", "/herbst", "/halloween", "/weihnachten", "/winter", "/advent", "/sommer", "/fruehling", "/ostern", "/blumen", "/sport", "/einhoerner", "/dinosaurier", "/bauernhof", "/obst", "/gemuese", "/meerestiere", "/weltraum", "/zahlen-lernen", "/wildtiere", "/buchstaben", "/sankt-martin", "/menschen", "/haustiere", "/blockwelt", "/berufe", "/ausschneiden", "/tanzen", "/autos", "/drachen", "/baufahrzeuge", "/deutschland", "/babys", "/maerchen", "/wetter", "/einsatzfahrzeuge", "/verkehrsmittel", "/nikolaus", "/kuchen-suesses", "/lesen", "/schulanfang", "/kalender.html",
            "/en/", "/en/preschool", "/en/animals", "/en/vehicles", "/en/alphabet",
            "/en/learning", "/en/characters", "/en/seasons", "/en/food-and-nature",
            "/en/autumn", "/en/halloween", "/en/christmas", "/en/winter", "/en/advent", "/en/summer", "/en/spring", "/en/easter", "/en/flowers", "/en/sports", "/en/unicorns", "/en/dinosaurs", "/en/farm", "/en/fruit", "/en/vegetables", "/en/sea-animals", "/en/space", "/en/numbers", "/en/wild-animals", "/en/letters", "/en/st-martins-day", "/en/people", "/en/pets", "/en/block-world", "/en/jobs", "/en/cutting-out", "/en/dancing", "/en/cars", "/en/dragons", "/en/construction-vehicles", "/en/germany", "/en/babies", "/en/fairy-tales", "/en/weather", "/en/emergency-vehicles", "/en/transportation", "/en/st-nicholas-day", "/en/cakes-and-sweets", "/en/reading", "/en/back-to-school", "/en/calendar.html",
            "/detail.html?id=1234567", "/detail.html?id=7654321", "/detail.html?id=abc-legacy",
        )]
        locs = [url[0].text for url in mod.ET.fromstring(xml)]
        self.assertEqual(locs, expected)
        self.assertEqual(mod.validate_xml(xml, mod.expected_previews(self.records)), 103)

    def translated(self, activity_id, title="Colouring page"):
        item = record(activity_id)
        item["translations"] = {"en": {"title": title}}
        return item

    def test_translated_activity_gets_english_detail_with_images_and_alternates(self):
        self.write_catalogue([self.translated("1234567"), record("7654321")])
        previews = mod.expected_previews(self.records)
        self.assertIsInstance(previews, mod.PreviewMap)
        self.assertEqual(previews.english, frozenset({"1234567"}))
        result = self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        self.assertEqual(result["urls"], 103)
        root = mod.ET.fromstring(self.paths.sitemap.read_bytes())
        entries = [(url[0].text, len(url) - 1) for url in root]
        german = mod.ORIGIN + "/detail.html?id=1234567"
        english = mod.ORIGIN + "/en/detail.html?id=1234567"
        index = [loc for loc, _ in entries].index(german)
        # loc is followed by the three hreflang alternates and the
        # activity's preview image on both pair members.
        self.assertEqual(entries[index][1], 4)
        self.assertEqual(entries[index + 1], (english, 4))
        self.assertNotIn(mod.ORIGIN + "/en/detail.html?id=7654321",
                         [loc for loc, _ in entries])

    def test_missing_or_empty_english_title_gets_no_english_detail(self):
        for translations in (None, {}, {"en": {}}, {"en": {"title": ""}},
                             {"en": {"title": "   "}}, {"en": {"title": 42}},
                             {"de": {"title": "Malvorlage"}}):
            with self.subTest(translations=translations):
                item = record("1234567")
                if translations is not None:
                    item["translations"] = translations
                self.assertEqual(mod.expected_previews([item]).english, frozenset())
        xml = mod.invoke_generator(self.generator, self.paths.catalog, self.catalog_sha)
        self.assertNotIn(b"/en/detail.html", xml)

    def test_forged_or_dropped_english_detail_rejected(self):
        self.write_catalogue([self.translated("1234567"), record("7654321")])
        xml = mod.invoke_generator(self.generator, self.paths.catalog, self.catalog_sha)
        previews = mod.expected_previews(self.records)
        forged = xml.replace(
            b"<loc>https://ausmalwiese.de/detail.html?id=7654321</loc>",
            b"<loc>https://ausmalwiese.de/en/detail.html?id=7654321</loc>")
        self.assertNotEqual(forged, xml)
        with self.assertRaisesRegex(mod.Block, "URL set invalid"):
            mod.validate_xml(forged, previews)
        dropped = re.sub(
            rb"  <url><loc>https://ausmalwiese\.de/en/detail\.html\?id=1234567</loc>.*?</url>\n",
            b"", xml)
        self.assertNotEqual(dropped, xml)
        with self.assertRaisesRegex(mod.Block, "URL set invalid"):
            mod.validate_xml(dropped, previews)

    def test_herbst_missing_duplicate_query_variant_wrong_order_and_detail_drift_reject(self):
        xml = mod.invoke_generator(self.generator, self.paths.catalog, self.catalog_sha)
        herbst = re.search(
            rb"  <url><loc>https://ausmalwiese\.de/herbst</loc>.*?</url>\n", xml).group(0)
        schulanfang = re.search(
            rb"  <url><loc>https://ausmalwiese\.de/schulanfang</loc>.*?</url>\n", xml).group(0)
        kalender = re.search(
            rb"  <url><loc>https://ausmalwiese\.de/kalender\.html</loc>.*?</url>\n", xml).group(0)
        self.assertIn(schulanfang + kalender, xml)
        cases = (
            xml.replace(herbst, b""),
            xml.replace(herbst, herbst + herbst),
            xml.replace(b"/herbst</loc>", b"/?topic=herbst</loc>"),
            xml.replace(schulanfang + kalender, kalender + schulanfang),
            xml.replace(b"/herbst</loc>", b"/ostern</loc>"),
            xml.replace(b"id=1234567</loc>", b"id=9999999</loc>"),
        )
        for candidate in cases:
            with self.subTest(candidate=candidate):
                with self.assertRaisesRegex(mod.Block, "URL set invalid"):
                    mod.validate_xml(candidate, mod.expected_previews(self.records))
        with mock.patch.object(mod, "MAX_SITEMAP", len(xml) - 1):
            with self.assertRaisesRegex(mod.Block, "size invalid"):
                mod.validate_xml(xml, mod.expected_previews(self.records))

    def test_exact_single_and_ordered_distinct_multi_previews(self):
        # The pinned generator only accepts versioned indexed previews on
        # 7-digit activities, in slot order and with relative spelling, and
        # a versioned entry forbids unindexed siblings; dedupe is therefore
        # exercised on the unindexed record below, whose two pages share one
        # preview spelled relatively and absolutely.
        item = record("7654321")
        base = "/media/7654321/"
        p1 = base + "preview-1.webp"
        p2 = base + "preview-2-" + "a" * 64 + ".webp"
        item["pages"] = [{"preview": value, "print": base + "print.png"}
                         for value in (p1, p2)]
        single = record("1234567")
        shared = "/media/1234567/preview.webp"
        single["pages"] = [{"preview": value, "print": "/media/1234567/print.png"}
                           for value in (shared, mod.ORIGIN + shared)]
        self.write_catalogue([item, single])
        out = self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        xml = self.paths.sitemap.read_bytes()
        root = mod.ET.fromstring(xml)
        images = {url[0].text: [child[0].text for child in list(url)[1:]
                                if child.tag == mod.IMAGE_NS + "image"] for url in root}
        self.assertEqual(out["urls"], 102)
        self.assertTrue(all(not images[url] for url in mod.STATIC_URLS))
        self.assertEqual(images[mod.ORIGIN + "/detail.html?id=7654321"],
                         [mod.ORIGIN + p1, mod.ORIGIN + p2])
        self.assertEqual(images[mod.ORIGIN + "/detail.html?id=1234567"],
                         [mod.ORIGIN + "/media/1234567/preview.webp"])
        self.assertNotIn(b"thumb.webp", xml)
        self.assertNotIn(b"print.png", xml)
        self.assertNotIn(b"/media/7654321/preview.webp", xml)

    def test_independent_catalogue_validation_rejects_bad_selected_previews(self):
        base = "/media/1234567/"
        for value in (None, 42, "", base + "print.png", base + "thumb.webp",
                      base + "preview-13.webp", base + "preview.webp?x=1",
                      base + "preview.webp#x", base + "../1234567/preview.webp",
                      base + "%2e%2e/preview.webp", base + "preview.webp\n",
                      "/media/7654321/preview.webp", "https://evil.example" + base + "preview.webp",
                      "https://ausmalwiese.de:443" + base + "preview.webp",
                      mod.ORIGIN.replace("://", "://user@", 1) + base + "preview.webp"):
            for multi in (False, True):
                with self.subTest(value=value, multi=multi):
                    item = record("1234567")
                    if multi:
                        item["pages"] = [{"preview": value, "print": base + "print-1.png"}]
                    else:
                        item["preview"] = value
                    self.write_catalogue([item])
                    with mock.patch.object(mod, "invoke_generator") as generator:
                        with self.assertRaises(mod.Block):
                            self.run_check()
                        generator.assert_not_called()
                    self.assertFalse(self.paths.stage.exists())

    def test_independent_xml_parity_and_shape_reject_tampering(self):
        item = record("1234567")
        base = "/media/1234567/"
        item["pages"] = [{"preview": base + f"preview-{n}.webp", "print": base + f"print-{n}.png"}
                         for n in (1, 2)]
        self.write_catalogue([item])
        xml = mod.invoke_generator(self.generator, self.paths.catalog, self.catalog_sha)
        expected = mod.expected_previews(self.records)
        first = b"<image:image><image:loc>https://ausmalwiese.de/media/1234567/preview-1.webp</image:loc></image:image>"
        second = first.replace(b"preview-1", b"preview-2")
        self.assertIn(first + second, xml)
        self.assertEqual(mod.validate_xml(xml, expected), 101)
        cases = (
            xml.replace(first, b""), xml.replace(first, first + first),
            xml.replace(first + second, second + first),
            xml.replace(first, first.replace(b"1234567", b"7654321")),
            xml.replace(first, first.replace(b"ausmalwiese.de", b"evil.example")),
            xml.replace(first, first.replace(b"preview-1.webp", b"thumb.webp")),
            xml.replace(first, first.replace(b"preview-1.webp", b"preview-1.webp?x=1")),
            xml.replace(first, first.replace(b"<image:image>", b"<image:image extra='1'>")),
            xml.replace(first, first.replace(b"<image:loc>", b"<image:loc extra='1'>")),
            xml.replace(first, first.replace(b"</image:loc>", b"</image:loc><image:title>x</image:title>")),
            xml.replace(first, first.replace(b"<image:loc>", b"<image:loc><extra/>")),
            xml.replace(first, first.replace(b"<image:loc>", b"<image:loc xmlns:extra='urn:test'>")),
            xml.replace(b'href="https://ausmalwiese.de/herbst"/></url>\n  <url><loc>https://ausmalwiese.de/halloween</loc>',
                        b'href="https://ausmalwiese.de/herbst"/>' + first + b'</url>\n  <url><loc>https://ausmalwiese.de/halloween</loc>'),
            xml.replace(b"sitemap-image/1.1", b"sitemap-image/9.9"),
            xml.replace(b"<urlset ", b"<urlset extra='1' "),
            xml.replace(b"<url>", b"<url extra='1'>", 1),
            xml.replace(b"<loc>", b"<loc extra='1'>", 1),
            xml.replace(b"<url>", b"<url>text", 1),
            xml.replace(b"<urlset ", b"<!DOCTYPE urlset [<!ENTITY x 'test'>]><urlset "),
            xml.replace(first, first + b"<!--comment-->"),
            xml.replace(first, first + b"<?unexpected x?>"),
        )
        for candidate in cases:
            with self.subTest(candidate=candidate[:100]):
                self.assertNotEqual(candidate, xml)
                with self.assertRaises(mod.Block):
                    mod.validate_xml(candidate, expected)
        with mock.patch.object(mod, "invoke_generator", return_value=cases[0]):
            with self.assertRaises(mod.Block):
                self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        self.assertFalse(self.paths.stage.exists())
        self.assertFalse(self.paths.sitemap.exists())

    def test_independent_limits_and_same_landing_url_preview_refresh(self):
        first = self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        item = self.records[0]
        item["preview"] = "/media/1234567/preview-" + "f" * 64 + ".webp"
        self.write_catalogue()
        second = self.run_apply(expected_catalog=self.catalog_sha, expected_prior=first["sitemap_sha256"])
        self.assertEqual(second["urls"], first["urls"])
        self.assertNotEqual(second["sitemap_sha256"], first["sitemap_sha256"])
        self.assertIn(item["preview"].encode(), self.paths.sitemap.read_bytes())
        with mock.patch.object(mod, "MAX_URLS", len(mod.STATIC_URLS) + 1):
            with self.assertRaisesRegex(mod.Block, "URL limit"):
                mod.expected_previews(self.records)
        item["pages"] = [{"preview": f"/media/1234567/preview-{n:064x}.webp", "print": "print.png"}
                         for n in range(1001)]
        with self.assertRaisesRegex(mod.Block, "image sitemap limit"):
            mod.expected_previews([item])
        item["pages"].pop()
        self.assertEqual(len(mod.expected_previews([item])["1234567"]), 1000)

    def test_vendor_url_limit_includes_onehundredtwo_static_urls(self):
        vendor = importlib.machinery.SourceFileLoader(
            "sitemap_vendor_bounds_under_test", str(VENDOR_PATH)).load_module()
        with mock.patch.object(vendor, "MAX_URLS", 102):
            self.assertIn("/herbst</loc>", vendor.generate_sitemap([record("1234567")]))
            with self.assertRaisesRegex(ValueError, "URL limit"):
                vendor.generate_sitemap(self.records)

    def test_exact_current_is_noop_without_staging(self):
        first = self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        second = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_prior=first["sitemap_sha256"])
        self.assertEqual(second["result"], "NO_OP_CURRENT")
        self.assertFalse(second["mutation_started"])
        self.assertFalse(self.paths.stage.exists())

    def test_changed_catalog_can_update_with_bound_prior_sitemap(self):
        first = self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        self.write_catalogue([record("7777777")])
        second = self.run_apply(expected_catalog=self.catalog_sha,
                                expected_prior=first["sitemap_sha256"])
        self.assertEqual(second["urls"], 101)
        self.assertNotEqual(second["sitemap_sha256"], first["sitemap_sha256"])
        self.assertIn(b"7777777", self.paths.sitemap.read_bytes())

    def test_apply_requires_exact_expected_values(self):
        with self.assertRaisesRegex(mod.Block, "apply requires"):
            self.run_apply()
        with self.assertRaisesRegex(mod.Block, "expected catalogue SHA-256 invalid"):
            self.run_apply(expected_catalog="bad", expected_prior="absent")
        with self.assertRaisesRegex(mod.Block, "expected prior sitemap SHA-256 invalid"):
            self.run_apply(expected_catalog=self.catalog_sha, expected_prior="unexpected")
        self.assertFalse(self.paths.stage.exists())

    def test_stale_catalogue_hash_blocks_before_mutation(self):
        with self.assertRaisesRegex(mod.Block, "catalogue snapshot drift"):
            self.run_apply(expected_catalog="0" * 64, expected_prior="absent")
        self.assertFalse(self.paths.stage.exists())

    def test_existing_target_requires_exact_previous_digest(self):
        self.paths.sitemap.write_bytes(b"older sitemap")
        self.paths.sitemap.chmod(0o644)
        with self.assertRaisesRegex(mod.Block, "prior sitemap state drift"):
            self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        self.assertEqual(self.paths.sitemap.read_bytes(), b"older sitemap")
        self.assertFalse(self.paths.stage.exists())

    def test_external_process_lock_conflict_fails_before_mutation(self):
        fd = os.open(self.lock, os.O_RDWR | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(mod.Block, "Drive ingest lock is busy"):
                self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        finally:
            os.close(fd)
        self.assertFalse(self.paths.stage.exists())

    def test_existing_stage_requires_manual_review(self):
        self.paths.stage.write_text("unexpected", encoding="utf-8")
        with self.assertRaisesRegex(mod.Block, "staged sitemap already exists"):
            self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent")
        self.assertEqual(self.paths.stage.read_text(), "unexpected")

    def test_symlink_catalogue_rejected(self):
        other = self.root / "external_catalogue"
        other.write_text(json.dumps(self.records), encoding="utf-8")
        self.paths.catalog.unlink()
        self.paths.catalog.symlink_to(other)
        with self.assertRaisesRegex(mod.Block, "metadata or type invalid"):
            self.run_check()

    def test_bad_catalogue_and_duplicate_ids_rejected(self):
        for broken in ([record("1234567"), record("1234567")],
                       [{"id": "bad&name", "title": "X"}], []):
            with self.subTest(broken=broken):
                self.write_catalogue(broken)
                with self.assertRaises(mod.Block):
                    self.run_check()
                self.assertFalse(self.paths.sitemap.exists())
        self.write_catalogue([record("1234567")])

    def test_tampered_generator_rejected(self):
        with self.generator.open("ab") as file:
            file.write(b"\n# changed")
        with self.assertRaisesRegex(mod.Block, "generator pinned Git blob mismatch"):
            self.run_check()

    def test_wrong_lock_mode_rejected(self):
        self.lock.chmod(0o644)
        with self.assertRaisesRegex(mod.Block, "metadata or type invalid"):
            self.run_check()

    def test_changed_catalogue_during_staging_preserves_old_target(self):
        old = b"old published sitemap"
        self.paths.sitemap.write_bytes(old)
        self.paths.sitemap.chmod(0o644)
        before = hashlib.sha256(old).hexdigest()
        original = mod.invoke_generator
        def tamper(generator, catalogue, digest, candidate=None):
            if candidate is not None:
                self.write_catalogue([record("3333333")])
            return original(generator, catalogue, digest, candidate)
        with mock.patch.object(mod, "invoke_generator", side_effect=tamper):
            with self.assertRaises(mod.Block):
                self.run_apply(expected_catalog=self.catalog_sha, expected_prior=before)
        self.assertEqual(self.paths.sitemap.read_bytes(), old)
        self.assertTrue(self.paths.stage.exists())

    def test_post_replace_http_failure_does_not_rollback(self):
        def bad_http(_):
            raise mod.Block("HTTP proof failed")
        with self.assertRaisesRegex(mod.Block, "HTTP proof failed"):
            self.run_apply(expected_catalog=self.catalog_sha, expected_prior="absent",
                           verify_http=bad_http)
        self.assertTrue(self.paths.sitemap.exists())
        self.assertFalse(self.paths.stage.exists())


if __name__ == "__main__":
    unittest.main()
