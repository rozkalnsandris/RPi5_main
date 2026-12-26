#!/usr/bin/env python3
"""Uninstalled source candidate for isolated ordinary sitemap fixtures only."""

from __future__ import annotations

import argparse
from coloring_pages_replacement_publication_v1 import fixture_root_for_lock, ordinary_lock
import contextlib
from dataclasses import dataclass
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import pwd
import grp
import re
import stat
import subprocess
import sys
from urllib.request import urlopen
import xml.etree.ElementTree as ET

OWNER = "andris"
CONTENT_ROOT = Path("/srv/coloring-pages-content")
TRUSTED_GENERATOR = Path("/usr/local/share/coloring-pages/coloring-pages-sitemap")
INSTALLED_ENTRYPOINT = Path("/usr/local/bin/coloring-pages-sitemap-publish")
GENERATOR_GIT_BLOB = "8440272cf5c8e152ec7ebc0131a82db13a61ea83"
ORIGIN = "https://ausmalwiese.de"
CATEGORY_ROUTES = ("tiere", "fahrzeuge", "alphabet", "lernen", "figuren", "jahreszeiten", "essen-natur")
STATIC_PATHS = (
    "/",
    "/kita",
    *( "/" + route for route in CATEGORY_ROUTES),
    "/herbst",
    "/halloween",
    "/weihnachten",
    "/winter",
    "/advent",
    "/sommer",
    "/fruehling",
    "/ostern",
    "/blumen",
    "/sport",
    "/einhoerner",
    "/dinosaurier",
    "/bauernhof",
    "/obst",
    "/gemuese",
    "/meerestiere",
    "/weltraum",
    "/zahlen-lernen",
    "/wildtiere",
    "/buchstaben",
    "/sankt-martin",
    "/menschen",
    "/haustiere",
    "/blockwelt",
    "/berufe",
    "/ausschneiden",
    "/tanzen",
    "/autos",
    "/drachen",
    "/baufahrzeuge",
    "/deutschland",
    "/babys",
    "/maerchen",
    "/wetter",
    "/einsatzfahrzeuge",
    "/verkehrsmittel",
    "/nikolaus",
    "/kuchen-suesses",
    "/lesen",
    "/schulanfang",
    "/kalender.html",
)
# Public English path for every German route, without the /en prefix. The
# German slug stays the internal catalogue/admin identity; only the English
# public path differs. This table is the single source of truth for English
# slugs: tools/build_english.py reads it from here, and the sitemap publisher
# pair in RPi5_main validates exactly the URLs derived from it.
EN_PATHS = {
    "/": "/",
    "/kita": "/preschool",
    "/kita/herbst": "/preschool/autumn",
    "/tiere": "/animals",
    "/fahrzeuge": "/vehicles",
    "/alphabet": "/alphabet",
    "/lernen": "/learning",
    "/figuren": "/characters",
    "/jahreszeiten": "/seasons",
    "/essen-natur": "/food-and-nature",
    "/herbst": "/autumn",
    "/halloween": "/halloween",
    "/weihnachten": "/christmas",
    "/winter": "/winter",
    "/advent": "/advent",
    "/sommer": "/summer",
    "/fruehling": "/spring",
    "/ostern": "/easter",
    "/blumen": "/flowers",
    "/sport": "/sports",
    "/einhoerner": "/unicorns",
    "/dinosaurier": "/dinosaurs",
    "/bauernhof": "/farm",
    "/obst": "/fruit",
    "/gemuese": "/vegetables",
    "/meerestiere": "/sea-animals",
    "/weltraum": "/space",
    "/zahlen-lernen": "/numbers",
    "/wildtiere": "/wild-animals",
    "/buchstaben": "/letters",
    "/sankt-martin": "/st-martins-day",
    "/menschen": "/people",
    "/haustiere": "/pets",
    "/blockwelt": "/block-world",
    "/berufe": "/jobs",
    "/ausschneiden": "/cutting-out",
    "/tanzen": "/dancing",
    "/autos": "/cars",
    "/drachen": "/dragons",
    "/baufahrzeuge": "/construction-vehicles",
    "/deutschland": "/germany",
    "/babys": "/babies",
    "/maerchen": "/fairy-tales",
    "/wetter": "/weather",
    "/einsatzfahrzeuge": "/emergency-vehicles",
    "/verkehrsmittel": "/transportation",
    "/nikolaus": "/st-nicholas-day",
    "/kuchen-suesses": "/cakes-and-sweets",
    "/lesen": "/reading",
    "/schulanfang": "/back-to-school",
    "/kalender.html": "/calendar.html",
    "/datenschutz.html": "/privacy-policy.html",
    "/impressum.html": "/legal-notice.html",
}


def en_path(path: str) -> str:
    """Public English path (without the /en prefix) for a German route."""
    return EN_PATHS.get(path, path)
# German routes first, then the same public routes in English; this mirrors
# the canonical generator pinned by GENERATOR_GIT_BLOB.
STATIC_URLS = tuple(
    [ORIGIN + path for path in STATIC_PATHS]
    + [ORIGIN + "/en" + en_path(path) for path in STATIC_PATHS]
)
LOCAL_SITEMAP = "http://127.0.0.1:9191/sitemap.xml"
SHA256 = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_CATALOGUE = 50_000_000
MAX_SITEMAP = 50_000_000
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
IMAGE_NAMESPACE = "http://www.google.com/schemas/sitemap-image/1.1"
XHTML_NAMESPACE = "http://www.w3.org/1999/xhtml"
NS = "{" + SITEMAP_NAMESPACE + "}"
IMAGE_NS = "{" + IMAGE_NAMESPACE + "}"
XHTML_NS = "{" + XHTML_NAMESPACE + "}"
MAX_URLS = 50_000
MAX_IMAGES_PER_URL = 1_000
PREVIEW_NAME = re.compile(r"preview(?:-(?:[1-9]|1[0-2]))?(?:-[0-9a-f]{64})?[.]webp")
XML_DECL = b'<?xml version="1.0" encoding="UTF-8"?>'


class Block(RuntimeError):
    pass


@dataclass(frozen=True)
class Paths:
    public: Path
    lock: Path
    generator: Path

    @property
    def catalog(self) -> Path:
        return self.public / "catalog.json"

    @property
    def sitemap(self) -> Path:
        return self.public / "sitemap.xml"

    @property
    def stage(self) -> Path:
        return self.public / ".sitemap.xml.publish.partial"


def require_identity(path: Path, uid: int, gid: int, mode: int, *, directory=False):
    try:
        info = path.lstat()
    except OSError as exc:
        raise Block("required path missing") from exc
    required = stat.S_ISDIR if directory else stat.S_ISREG
    if (not required(info.st_mode) or path.is_symlink()
        or info.st_uid != uid or info.st_gid != gid
        or stat.S_IMODE(info.st_mode) != mode):
        raise Block("path metadata or type invalid")
    return info


def secure_bytes(path: Path, uid: int, gid: int, mode: int, limit: int):
    identity = require_identity(path, uid, gid, mode)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        actual = os.fstat(fd)
        if (actual.st_dev, actual.st_ino) != (identity.st_dev, identity.st_ino):
            raise Block("file identity changed")
        if actual.st_size > limit:
            raise Block("file exceeds maximum bytes")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise Block("file exceeds maximum bytes")
        return actual, data
    finally:
        os.close(fd)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generator_blob(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


@contextlib.contextmanager
def locked(path: Path, uid: int, gid: int):
    try:
        with ordinary_lock(path, uid, gid):
            yield
    except (OSError, RuntimeError) as exc:
        raise Block("candidate publication lock or reservation blocked") from exc


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


class PreviewMap(dict):
    """Preview image sets plus the IDs that also publish an English page."""

    english = frozenset()


def expected_previews(records):
    """Independently derive ordered public image sets from locked catalogue data."""
    if not isinstance(records, list) or not records:
        raise Block("catalogue is missing activities")
    if len(records) > MAX_URLS - len(STATIC_URLS):
        raise Block("catalogue exceeds sitemap URL limit")
    result = PreviewMap()
    english_ids = set()
    for item in records:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not ID.fullmatch(item["id"]):
            raise Block("catalogue contains invalid ID")
        name = item["id"]
        if name in result:
            raise Block("catalogue contains duplicate ID")
        if not nonempty(item.get("title")) or not nonempty(item.get("thumb")):
            raise Block("catalogue entry is not renderable")
        pages = item.get("pages", [item])
        if not isinstance(pages, list) or not pages:
            raise Block("catalogue entry is not renderable")
        prefix = "/media/" + name + "/"
        images = {}
        for page in pages:
            if not isinstance(page, dict) or not nonempty(page.get("print")):
                raise Block("catalogue entry is not renderable")
            value = page.get("preview")
            if not isinstance(value, str):
                raise Block("catalogue preview URL invalid")
            path = value[len(ORIGIN):] if value.startswith(ORIGIN + "/") else value
            if not path.startswith(prefix) or not PREVIEW_NAME.fullmatch(path[len(prefix):]):
                raise Block("catalogue preview URL invalid")
            images[ORIGIN + path] = None
            if len(images) > MAX_IMAGES_PER_URL:
                raise Block("catalogue exceeds image sitemap limit")
        result[name] = list(images)
        translations = item.get("translations")
        english = translations.get("en") if isinstance(translations, dict) else None
        if isinstance(english, dict) and nonempty(english.get("title")):
            english_ids.add(name)
    result.english = frozenset(english_ids)
    return result


def catalogue_snapshot(paths: Paths, uid: int, gid: int):
    info, data = secure_bytes(paths.catalog, uid, gid, 0o644, MAX_CATALOGUE)
    try:
        records = json.loads(data.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise Block("catalogue JSON invalid") from exc
    return info, data, expected_previews(records)


def prior_target(paths: Paths, uid: int, gid: int):
    if not os.path.lexists(paths.sitemap):
        return "absent"
    _, content = secure_bytes(paths.sitemap, uid, gid, 0o644, MAX_SITEMAP)
    return sha(content)


def blank(text):
    return text is None or not text.strip()


def exact_leaf(node, tag):
    return node.tag == tag and not node.attrib and len(node) == 0 and blank(node.tail)


def validate_xml(data: bytes, previews: dict[str, list[str]]):
    if not data or len(data) > MAX_SITEMAP:
        raise Block("candidate XML size invalid")
    # The canonical generator emits only ASCII URL data. Reject declarations,
    # entities, comments/CDATA and processing instructions before XML parsing.
    if (not data.isascii() or not data.startswith(XML_DECL)
            or b"<!" in data or b"&" in data or b"<?" in data[len(XML_DECL):]):
        raise Block("candidate XML syntax invalid")
    namespaces = []
    try:
        parser = ET.iterparse(io.BytesIO(data), events=("start-ns", "end"))
        for event, element in parser:
            if event == "start-ns":
                namespaces.append(element)
                if len(namespaces) > 3:
                    raise Block("candidate XML namespace invalid")
        root = parser.root
    except ET.ParseError as exc:
        raise Block("candidate XML invalid") from exc
    if namespaces != [("", SITEMAP_NAMESPACE), ("image", IMAGE_NAMESPACE),
                      ("xhtml", XHTML_NAMESPACE)]:
        raise Block("candidate XML namespace invalid")
    if root.tag != NS + "urlset" or root.attrib or not blank(root.text) or not blank(root.tail):
        raise Block("candidate XML root invalid")

    def pair(de_url, en_url):
        return [("de", de_url), ("en", en_url), ("x-default", de_url)]

    expected = []
    for prefix in ("", "/en"):
        for path in STATIC_PATHS:
            de_url = ORIGIN + path
            en_url = ORIGIN + "/en" + en_path(path)
            expected.append((en_url if prefix else de_url, pair(de_url, en_url), []))
    english = getattr(previews, "english", frozenset())
    for name in sorted(previews):
        de_url = ORIGIN + "/detail.html?id=" + name
        en_url = ORIGIN + "/en/detail.html?id=" + name
        alternates = pair(de_url, en_url) if name in english else []
        expected.append((de_url, alternates, previews[name]))
        if name in english:
            expected.append((en_url, alternates, previews[name]))
    if len(root) != len(expected) or len(root) > MAX_URLS:
        raise Block("candidate XML URL set invalid")
    for url, (location, alternates, images) in zip(root, expected):
        if (url.tag != NS + "url" or url.attrib or not blank(url.text)
                or not blank(url.tail) or not len(url) or not exact_leaf(url[0], NS + "loc")):
            raise Block("candidate XML shape invalid")
        if url[0].text != location:
            raise Block("candidate XML URL set invalid")
        if len(url) - 1 - len(alternates) != len(images) or len(images) > MAX_IMAGES_PER_URL:
            raise Block("candidate XML image set invalid")
        for link, (hreflang, href) in zip(list(url)[1:1 + len(alternates)], alternates):
            if (link.tag != XHTML_NS + "link"
                    or link.attrib != {"rel": "alternate", "hreflang": hreflang, "href": href}
                    or len(link) != 0 or not blank(link.text) or not blank(link.tail)):
                raise Block("candidate XML alternate shape invalid")
        for image, expected_url in zip(list(url)[1 + len(alternates):], images):
            if (image.tag != IMAGE_NS + "image" or image.attrib or not blank(image.text)
                    or not blank(image.tail) or len(image) != 1
                    or not exact_leaf(image[0], IMAGE_NS + "loc")):
                raise Block("candidate XML image shape invalid")
            if image[0].text != expected_url:
                raise Block("candidate XML image set invalid")
    return len(root)


def invoke_generator(generator: Path, catalog: Path, expected: str, candidate=None):
    argv = [sys.executable, "-I", str(generator), "--catalog", str(catalog),
            "--expected-catalog-sha256", expected]
    if candidate is not None:
        argv += ["--verify-sitemap", str(candidate)]
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Block("trusted generator invocation failed") from exc
    if done.returncode != 0 or done.stderr or len(done.stdout) > MAX_SITEMAP:
        raise Block("trusted generator rejected catalogue/candidate")
    return done.stdout


def verify_endpoint(expected: bytes):
    raise Block("candidate HTTP disabled; use synthetic capture")


def process(paths: Paths, *, apply: bool, expected_catalog: str | None = None,
            expected_prior: str | None = None, uid: int, gid: int,
            generator_uid: int, generator_gid: int, generator_mode: int = 0o444,
            verify_http=None):
    root = fixture_root_for_lock(paths.lock)
    if paths.public != root / 'public' or paths.generator != root / 'staging/generator.py':
        raise Block('candidate fixture paths invalid')
    if apply and not callable(verify_http):
        raise Block('candidate apply requires synthetic HTTP verifier')
    if expected_catalog is not None and not SHA256.fullmatch(expected_catalog):
        raise Block("expected catalogue SHA-256 invalid")
    if expected_prior is not None and expected_prior != "absent" and not SHA256.fullmatch(expected_prior):
        raise Block("expected prior sitemap SHA-256 invalid")
    if apply and (expected_catalog is None or expected_prior is None):
        raise Block("apply requires both exact expected hashes")
    require_identity(paths.public, uid, gid, 0o755, directory=True)
    require_identity(paths.lock.parent, uid, gid, 0o755, directory=True)
    _, genbytes = secure_bytes(paths.generator, generator_uid, generator_gid,
                               generator_mode, 100_000)
    if generator_blob(genbytes) != GENERATOR_GIT_BLOB:
        raise Block("generator pinned Git blob mismatch")
    with locked(paths.lock, uid, gid):
        old_info, catalog_data, previews = catalogue_snapshot(paths, uid, gid)
        catalog_hash = sha(catalog_data)
        if expected_catalog is not None and catalog_hash != expected_catalog:
            raise Block("catalogue snapshot drift")
        current = prior_target(paths, uid, gid)
        if expected_prior is not None and current != expected_prior:
            raise Block("prior sitemap state drift")
        xml = invoke_generator(paths.generator, paths.catalog, catalog_hash)
        count = validate_xml(xml, previews)
        desired = sha(xml)
        if not apply:
            return {"result": "CHECK_PASS", "catalog_sha256": catalog_hash,
                    "sitemap_sha256": desired, "previous_sha256": current,
                    "urls": count, "mutation_started": False}
        if current == desired:
            return {"result": "NO_OP_CURRENT", "catalog_sha256": catalog_hash,
                    "sitemap_sha256": desired, "urls": count,
                    "mutation_started": False}
        if os.path.lexists(paths.stage):
            raise Block("staged sitemap already exists; manual review required")
        if paths.public.stat().st_dev != paths.lock.parent.stat().st_dev:
            raise Block("public and ingest state are on different filesystems")
        # First authorized LIVE mutation. Never automatically retry, clean or roll back.
        fd = os.open(paths.stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            stage_info = os.fstat(fd)
            if stage_info.st_dev != paths.public.stat().st_dev:
                raise Block("staged sitemap on a different filesystem")
            written = 0
            while written < len(xml):
                size = os.write(fd, xml[written:])
                if size <= 0:
                    raise Block("staging write failed")
                written += size
            os.fchmod(fd, 0o644)
            os.fsync(fd)
        finally:
            os.close(fd)
        _, staged = secure_bytes(paths.stage, uid, gid, 0o644, MAX_SITEMAP)
        if staged != xml or sha(staged) != desired:
            raise Block("staged sitemap byte identity drift")
        verified = invoke_generator(paths.generator, paths.catalog, catalog_hash, paths.stage)
        if verified:
            raise Block("generator candidate verifier unexpectedly emitted XML")
        newer, current_catalog, _ = catalogue_snapshot(paths, uid, gid)
        if ((newer.st_dev, newer.st_ino, newer.st_mtime_ns, newer.st_size)
                != (old_info.st_dev, old_info.st_ino, old_info.st_mtime_ns, old_info.st_size)
                or sha(current_catalog) != catalog_hash):
            raise Block("catalogue changed before replacement")
        if prior_target(paths, uid, gid) != current:
            raise Block("existing sitemap changed before replacement")
        os.replace(paths.stage, paths.sitemap)
        directory = os.open(paths.public, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        _, result = secure_bytes(paths.sitemap, uid, gid, 0o644, MAX_SITEMAP)
        if result != xml:
            raise Block("published sitemap bytes changed")
        verify_http(xml)
        return {"result": "PUBLISH_PASS", "catalog_sha256": catalog_hash,
                "sitemap_sha256": desired, "urls": count, "mutation_started": True}


def main(argv=None):
    print("candidate sitemap dispatch disabled", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
