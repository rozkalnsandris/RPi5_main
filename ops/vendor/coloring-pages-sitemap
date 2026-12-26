#!/usr/bin/env python3
"""Read-only XML sitemap builder for an already published coloring-page catalogue.

This helper is deliberately not wired into the LIVE importer or nginx. It writes
XML to stdout only; publication requires a separately reviewed runtime contract.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

ORIGIN = "https://ausmalwiese.de"
CATEGORY_ROUTES = ("tiere", "fahrzeuge", "alphabet", "lernen", "figuren", "jahreszeiten", "essen-natur")
PILOT_TOPIC_ROUTES = ("herbst", "halloween", "weihnachten", "winter", "advent", "sommer", "fruehling", "ostern", "blumen", "sport", "einhoerner", "dinosaurier", "bauernhof", "obst", "gemuese", "meerestiere", "weltraum", "zahlen-lernen", "wildtiere", "buchstaben", "sankt-martin", "menschen", "haustiere", "blockwelt", "berufe", "ausschneiden", "tanzen", "autos", "drachen", "baufahrzeuge", "deutschland", "babys", "maerchen", "wetter", "einsatzfahrzeuge", "verkehrsmittel", "nikolaus", "kuchen-suesses", "lesen", "schulanfang")
STATIC_PATHS = (
    "/",
    "/kita",
    *(f"/{route}" for route in CATEGORY_ROUTES),
    *(f"/{route}" for route in PILOT_TOPIC_ROUTES),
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


# German routes first, then the same public routes in English.
STATIC_URLS = tuple(
    [f"{ORIGIN}{path}" for path in STATIC_PATHS]
    + [f"{ORIGIN}/en{en_path(path)}" for path in STATIC_PATHS]
)
MAX_URLS = 50_000
MAX_BYTES = 50_000_000
MAX_IMAGES_PER_URL = 1_000
IMAGE_NAMESPACE = "http://www.google.com/schemas/sitemap-image/1.1"
XHTML_NAMESPACE = "http://www.w3.org/1999/xhtml"
# Stable importer names and immutable full-SHA-256 derivative corrections.
PREVIEW_FILENAME = re.compile(r"preview(?:-([1-9]|1[0-2]))?(?:-([0-9a-f]{64}))?\.webp")
ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_renderable(entry: dict[str, object]) -> bool:
    """Match the fields required by the current detail-page catalogue contract."""
    if not nonempty(entry.get("title")) or not nonempty(entry.get("thumb")):
        return False
    if "pages" in entry:
        pages = entry["pages"]
        return (
            isinstance(pages, list)
            and bool(pages)
            and all(
                isinstance(page, dict)
                and nonempty(page.get("preview"))
                and nonempty(page.get("print"))
                for page in pages
            )
        )
    return nonempty(entry.get("preview")) and nonempty(entry.get("print"))


def preview_urls(entry: dict[str, object], activity_id: str) -> list[str]:
    """Select the actual preview fields used by the detail UI, in page order."""
    pages = entry["pages"] if "pages" in entry else [entry]
    prefix = f"/media/{activity_id}/"
    seen: set[str] = set()
    result: list[str] = []
    indexed_count = 0
    versioned_indexed = False
    for index, page in enumerate(pages, 1):
        value = page.get("preview")
        # Accept only the literal canonical path or exact same-origin absolute
        # spelling. No URL decoding/normalization, external hosts, credentials,
        # alternate authorities, traversal, escapes, query or fragment.
        path = value.removeprefix(ORIGIN) if isinstance(value, str) else ""
        match = PREVIEW_FILENAME.fullmatch(path[len(prefix):]) if path.startswith(prefix) else None
        if not match:
            raise ValueError(f"catalogue contains an invalid preview URL: {activity_id}")
        slot, digest = match.groups()
        if slot is not None:
            indexed_count += 1
            if int(slot) != index:
                raise ValueError(f"catalogue contains an invalid preview slot: {activity_id}")
            if digest is not None:
                versioned_indexed = True
                if ("pages" not in entry or not 2 <= len(pages) <= 12
                        or not re.fullmatch(r"[0-9]{7}", activity_id) or value != path):
                    raise ValueError(f"catalogue contains an invalid versioned preview: {activity_id}")
        url = ORIGIN + path
        if url not in seen:
            if len(result) >= MAX_IMAGES_PER_URL:
                raise ValueError(f"activity exceeds image sitemap limit: {activity_id}")
            seen.add(url)
            result.append(url)
    if versioned_indexed and indexed_count != len(pages):
        raise ValueError(f"catalogue mixes indexed and unindexed previews: {activity_id}")
    return result


def generate_sitemap(catalog: object) -> str:
    """Emit canonical activity URLs and their actual public preview images."""
    if not isinstance(catalog, list):
        raise ValueError("catalogue must be an array")
    if 2 * len(catalog) > MAX_URLS - len(STATIC_URLS):
        raise ValueError("catalogue exceeds single-sitemap URL limit")

    activities: dict[str, dict[str, object]] = {}
    for entry in catalog:
        if not isinstance(entry, dict):
            raise ValueError("catalogue contains a non-object entry")
        activity_id = entry.get("id")
        if not isinstance(activity_id, str) or not ID_PATTERN.fullmatch(activity_id):
            raise ValueError("catalogue contains an invalid activity ID")
        if activity_id in activities:
            raise ValueError(f"catalogue contains duplicate ID: {activity_id}")
        if not is_renderable(entry):
            raise ValueError(f"catalogue entry is not renderable: {activity_id}")
        activities[activity_id] = entry

    def alternates(de_url: str, en_url: str) -> str:
        """hreflang cluster for a DE/EN pair; x-default points at German."""
        return "".join(
            f'<xhtml:link rel="alternate" hreflang="{locale}" '
            f'href="{escape(target, {chr(34): "&quot;"})}"/>'
            for locale, target in (("de", de_url), ("en", en_url), ("x-default", de_url))
        )

    static_lines = []
    for prefix in ("", "/en"):
        for path in STATIC_PATHS:
            de_url = f"{ORIGIN}{path}"
            en_url = f"{ORIGIN}/en{en_path(path)}"
            static_lines.append(
                f"  <url><loc>{escape(en_url if prefix else de_url)}</loc>"
                f"{alternates(de_url, en_url)}</url>"
            )
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="{IMAGE_NAMESPACE}" xmlns:xhtml="{XHTML_NAMESPACE}">',
        *static_lines,
    ]
    # Include the closing tag and final newline in the byte budget.
    size = sum(len(line.encode("utf-8")) + 1 for line in lines) + len("</urlset>\n")
    for activity_id in sorted(activities):
        url = f"{ORIGIN}/detail.html?id={quote(activity_id, safe='')}"
        images = preview_urls(activities[activity_id], activity_id)
        # English detail URLs only for catalogue records that carry a
        # published English translation; only those pairs carry hreflang
        # alternates, and the English entry lists the same preview images.
        translations = activities[activity_id].get("translations")
        english = translations.get("en") if isinstance(translations, dict) else None
        en_line = None
        pair_links = ""
        if isinstance(english, dict) and nonempty(english.get("title")):
            en_url = f"{ORIGIN}/en/detail.html?id={quote(activity_id, safe='')}"
            pair_links = alternates(url, en_url)
        tags = "".join(
            f"<image:image><image:loc>{escape(image)}</image:loc></image:image>"
            for image in images
        )
        if pair_links:
            en_line = f"  <url><loc>{escape(en_url)}</loc>{pair_links}{tags}</url>"
        line = f"  <url><loc>{escape(url)}</loc>{pair_links}{tags}</url>"
        size += len(line.encode("utf-8")) + 1
        if en_line is not None:
            size += len(en_line.encode("utf-8")) + 1
        if size > MAX_BYTES:
            raise ValueError("sitemap exceeds uncompressed size limit")
        lines.append(line)
        if en_line is not None:
            lines.append(en_line)
    if size > MAX_BYTES:
        raise ValueError("sitemap exceeds uncompressed size limit")
    lines.extend(("</urlset>", ""))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument(
        "--expected-catalog-sha256",
        help="Require the exact SHA-256 of the published catalogue's raw bytes",
    )
    parser.add_argument(
        "--verify-sitemap",
        type=Path,
        help="Verify a candidate XML file byte-for-byte without writing or emitting XML",
    )
    args = parser.parse_args()
    try:
        if args.verify_sitemap is not None and args.expected_catalog_sha256 is None:
            raise ValueError("sitemap verification requires --expected-catalog-sha256")
        catalog_bytes = args.catalog.read_bytes()
        expected = args.expected_catalog_sha256
        if expected is not None:
            if not SHA256_PATTERN.fullmatch(expected):
                raise ValueError("expected catalogue SHA-256 must be 64 lowercase hex characters")
            if hashlib.sha256(catalog_bytes).hexdigest() != expected:
                raise ValueError("catalogue SHA-256 does not match the expected snapshot")
        catalog = json.loads(catalog_bytes.decode("utf-8"))
        sitemap = generate_sitemap(catalog)
        if args.verify_sitemap is not None:
            expected_xml = sitemap.encode("utf-8")
            # Read at most one excess byte: oversized or modified candidates fail.
            with args.verify_sitemap.open("rb") as candidate:
                actual_xml = candidate.read(len(expected_xml) + 1)
            if actual_xml != expected_xml:
                raise ValueError("candidate sitemap differs from exact catalogue XML")
            return 0
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"SITEMAP_ERROR: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(sitemap)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
