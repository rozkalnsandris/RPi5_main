"""Unshipped activity replacement core; no CLI or production adapter (#668)."""
from __future__ import annotations

import copy
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import stat
import warnings
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageChops

MAX_FILE = 32 * 1024 * 1024
MAX_CATALOG = 32 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
# Deliberately conservative isolated-core limits; not a production retention policy.
MAX_HISTORY_JOBS = 64
MAX_HISTORY_BYTES = 512 * 1024 * 1024
HASH = r"[0-9a-f]{64}"
ID = r"[0-9]{7}"
REQUEST = r"[0-9a-f]{32}"
EXCLUDED = frozenset("""
3398005 2997759 8100589 8203063 5302250 6266418
0678119 0901643 2314419 2775405 2889626 3798896
7297970 6815543 5809727 0613080 1377848 2381761
1066839 1182412 2326012 3912267 3147286 7078476 7884237
2612596 0821068 0254850 6573390 8919636 0930109 1785175 5710253
""".split())


class ReplacementError(ValueError):
    """Fail closed; a post-intent failure must not be retried."""


def fail(message):
    raise ReplacementError(message)


def load_helper(name, filename):
    loader = importlib.machinery.SourceFileLoader(name, str(Path(__file__).with_name(filename)))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


importer = load_helper("replacement_importer", "coloring-pages-import")
master = load_helper("replacement_print_master", "coloring-pages-print-master")


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(data):
    return {"sha256": digest(data), "size_bytes": len(data)}


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail("duplicate JSON key")
        result[key] = value
    return result


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=lambda _: fail("non-finite JSON value"))
    except RecursionError as exc:
        raise ReplacementError("JSON nesting exceeds decoder limit") from exc


def existing_dir(path):
    for item in reversed((path, *path.parents)):
        if not stat.S_ISDIR(item.lstat().st_mode):
            fail("unsafe directory")
    return path


def present(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def read_bytes(path, limit=MAX_FILE):
    existing_dir(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit or info.st_nlink != 1:
            fail("unsafe or oversized file")
        data = stream.read(limit + 1)
        if len(data) != info.st_size or (os.fstat(stream.fileno()).st_mtime_ns,
                os.fstat(stream.fileno()).st_ctime_ns) != (info.st_mtime_ns, info.st_ctime_ns):
            fail("file changed while reading")
        return data


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, data, mode=0o600):
    existing_dir(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as stream:
        os.fchmod(stream.fileno(), mode)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)
    if read_bytes(path, max(MAX_FILE, len(data))) != data:
        fail("write verification failed")


def mkdir_private(path):
    if not present(path):
        os.mkdir(path, 0o700)
        sync_dir(path.parent)
    existing_dir(path)


@contextmanager
def publication_lock(root):
    path = root / "state/drive-ingest/.lock"
    existing_dir(path.parent)
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_mode & 0o777 != 0o600
                or info.st_uid != os.geteuid() or info.st_gid != os.getegid()):
            fail("unsafe publication lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ReplacementError("publication lock busy") from exc
        def check_lock():
            existing_dir(path.parent)
            current = path.lstat()
            held = os.fstat(fd)
            if ((current.st_dev, current.st_ino) != (held.st_dev, held.st_ino)
                    or held.st_nlink != 1 or held.st_mode & 0o777 != 0o600
                    or held.st_uid != os.geteuid() or held.st_gid != os.getegid()
                    or not stat.S_ISREG(current.st_mode)):
                fail("publication lock inode changed")
        check_lock()
        yield check_lock
    finally:
        os.close(fd)


def valid_identity(value):
    return (isinstance(value, dict) and set(value) == {"sha256", "size_bytes"}
            and matches(HASH, value["sha256"]) and type(value["size_bytes"]) is int
            and 0 < value["size_bytes"] <= MAX_FILE)


def validate_request(value, request_id):
    keys = {"schema", "request_id", "activity_id", "page_index", "catalog_sha256",
            "categories_sha256", "topics_sha256", "old", "prepared"}
    if (not isinstance(value, dict) or set(value) != keys
            or value["schema"] != "replace-activity-page-v1"
            or value["request_id"] != request_id or not matches(ID, value["activity_id"])
            or type(value["page_index"]) is not int or not 1 <= value["page_index"] <= 12
            or any(not matches(HASH, value[k]) for k in ("catalog_sha256", "categories_sha256", "topics_sha256"))
            or not isinstance(value["old"], dict) or set(value["old"]) != {"master", "print", "preview"}
            or any(not valid_identity(v) for v in value["old"].values())
            or not valid_identity(value["prepared"])):
        fail("invalid request")


def validate_record(record, activity, index, print_hash):
    keys = {"activity_id", "page_index", "request_id", "pointers", "identities",
            "source_filename", "prior_pointers", "prior_catalog_sha256"}
    roles = {"master", "print", "preview"} | ({"thumb"} if index == 1 else set())
    if (not isinstance(record, dict) or set(record) != keys
            or record["activity_id"] != activity or type(record["page_index"]) is not int
            or record["page_index"] != index or not matches(REQUEST, record["request_id"])
            or not matches(HASH, record["prior_catalog_sha256"])
            or not isinstance(record["identities"], dict) or set(record["identities"]) != roles
            or any(not valid_identity(v) for v in record["identities"].values())
            or record["identities"]["print"]["sha256"] != print_hash):
        fail("invalid private identity record")
    identities = record["identities"]
    if record["source_filename"] != f"source-{index}-{identities['master']['sha256']}.png":
        fail("invalid private source filename")
    expected = {}
    for role in roles - {"master"}:
        stem = role if role == "thumb" else f"{role}-{index}"
        extension = "png" if role == "print" else "webp"
        expected[role] = f"/media/{activity}/{stem}-{identities[role]['sha256']}.{extension}"
    if record["pointers"] != expected:
        fail("invalid private identity pointers")
    previous = record["prior_pointers"]
    if not isinstance(previous, dict) or set(previous) != roles - {"master"}:
        fail("invalid prior pointers")
    for role, url in previous.items():
        stem = role if role == "thumb" else f"{role}-{index}"
        extension = "png" if role == "print" else "webp"
        if not matches(rf"/media/{activity}/{stem}(?:-{HASH})?\.{extension}", url):
            fail("invalid prior pointer")


def validate_prior_job(root, state, previous, read=read_bytes):
    if not matches(REQUEST, previous.name):
        fail("unresolved prior request")
    existing_dir(previous)
    if not present(previous / "committed.json") or not present(previous / "intent.json"):
        fail("unresolved prior request")
    intent = decode(read(previous / "intent.json", MAX_MANIFEST))
    receipt = decode(read(previous / "committed.json", MAX_MANIFEST))
    if (not isinstance(intent, dict) or set(intent) != {"manifest_sha256", "request", "record",
            "old_catalog_sha256", "candidate_catalog_sha256"}):
        fail("invalid prior intent")
    request = intent["request"]
    validate_request(request, previous.name)
    manifest = read(previous / "manifest.json", MAX_MANIFEST)
    if (intent["manifest_sha256"] != digest(manifest)
            or decode(manifest) != request
            or intent["old_catalog_sha256"] != request["catalog_sha256"]
            or not matches(HASH, intent["candidate_catalog_sha256"])
            or receipt != {"status": "COMMITTED_LOCAL_ONLY",
                           "catalog_sha256": intent["candidate_catalog_sha256"]}):
        fail("invalid prior commit receipt")
    raw = read(previous / "catalog.json", MAX_CATALOG)
    if digest(raw) != intent["candidate_catalog_sha256"]:
        fail("invalid prior candidate catalogue")
    activity, index = request["activity_id"], request["page_index"]
    record = intent["record"]
    if not isinstance(record, dict):
        fail("invalid prior identity record")
    identities = record.get("identities")
    if not isinstance(identities, dict) or not valid_identity(identities.get("print")):
        fail("invalid prior print identity")
    print_hash = identities["print"]["sha256"]
    validate_record(record, activity, index, print_hash)
    if (record["request_id"] != previous.name
            or record["prior_catalog_sha256"] != request["catalog_sha256"]
            or record["identities"]["master"] != request["prepared"]):
        fail("prior request binding mismatch")
    saved = decode(read(state / activity / str(index) / f"{print_hash}.json", MAX_MANIFEST))
    if saved != record:
        fail("prior record mismatch")
    candidate = decode(raw)
    if not isinstance(candidate, list):
        fail("invalid prior candidate")
    entries = [e for e in candidate if isinstance(e, dict) and e.get("id") == activity]
    if len(entries) != 1:
        fail("invalid prior candidate activity")
    entry = entries[0]
    pages = entry.get("pages")
    if not isinstance(pages, list) or not 2 <= len(pages) <= 12 or index > len(pages):
        fail("invalid prior candidate slot")
    page = pages[index - 1]
    if not isinstance(page, dict) or any(page.get(k) != record["pointers"][k] for k in ("print", "preview")):
        fail("prior candidate pointer mismatch")
    if (not isinstance(pages[0], dict)
            or any(entry.get(k) != pages[0].get(k) for k in ("print", "preview"))
            or (index == 1 and entry.get("thumb") != record["pointers"]["thumb"])):
        fail("prior candidate alias mismatch")
    old_raw = read(previous / "old_catalog.json", MAX_CATALOG)
    if digest(old_raw) != request["catalog_sha256"]:
        fail("prior old catalogue mismatch")
    old_catalog = decode(old_raw)
    if not isinstance(old_catalog, list):
        fail("invalid prior old catalogue")
    matches_old = [e for e in old_catalog if isinstance(e, dict) and e.get("id") == activity]
    if len(matches_old) != 1:
        fail("invalid prior old activity")
    old_entry = matches_old[0]
    old_pages = old_entry.get("pages")
    if (not isinstance(old_pages, list) or len(old_pages) != len(pages)
            or not isinstance(old_pages[0], dict)
            or not isinstance(old_pages[index - 1], dict)
            or any(old_entry.get(k) != old_pages[0].get(k) for k in ("print", "preview"))
            or any(old_pages[index - 1].get(k) != record["prior_pointers"][k]
                   for k in ("print", "preview"))
            or (index == 1 and old_entry.get("thumb") != record["prior_pointers"]["thumb"])):
        fail("prior old pointer mismatch")
    old_pages[index - 1].update({k: record["pointers"][k] for k in ("print", "preview")})
    if index == 1:
        old_entry.update(record["pointers"])
    if encoded(old_catalog) != raw:
        fail("prior candidate changed unrelated catalogue data")
    # Bind the preceding physical print/preview bytes to the approved old identity.
    # A preceding versioned master is linked to its committed job in scan_history.
    for role, url in record["prior_pointers"].items():
        old_data = read(root / "public" / url[1:])
        suffix = "png" if role == "print" else "webp"
        stem = role if role == "thumb" else f"{role}-{index}"
        version = re.fullmatch(rf"/media/{activity}/{stem}(?:-({HASH}))?\.{suffix}", url)[1]
        if (version and digest(old_data) != version
                or role in request["old"] and identity(old_data) != request["old"][role]):
            fail("prior old media mismatch")
    if record["prior_pointers"]["print"] == f"/media/{activity}/print-{index}.png":
        if identity(read(root / "originals" / activity / f"source-{index}.png")) != request["old"]["master"]:
            fail("prior old master mismatch")
    expected_files = {"intent.json", "committed.json", "manifest.json", "old_catalog.json", "catalog.json",
                      record["source_filename"]} | {url.rsplit("/", 1)[1] for url in record["pointers"].values()}
    with os.scandir(previous) as items:
        for item in items:
            if item.name not in expected_files:
                fail("orphan prior job evidence")
            expected_files.remove(item.name)
    if expected_files:
        fail("missing prior job evidence")
    for role, value in identities.items():
        if role == "master":
            name = record["source_filename"]
            path = root / "originals" / activity / name
        else:
            url = record["pointers"][role]
            name = url.rsplit("/", 1)[1]
            path = root / "public" / url[1:]
        if identity(read(path)) != value or identity(read(previous / name)) != value:
            fail("prior immutable asset mismatch")
    return (activity, index, print_hash), (record, request, digest(encoded(intent)))


def scan_history(root, state, requests, *, current_job=None, reserve_bytes=0):
    """Bound complete history, including reserved future validation reads."""
    if not 0 <= reserve_bytes <= MAX_HISTORY_BYTES:
        fail("prior history byte limit exceeded")
    remaining = MAX_HISTORY_BYTES - reserve_bytes

    def read(path, limit=MAX_FILE):
        nonlocal remaining
        if remaining <= 0:
            fail("prior history byte limit exceeded")
        data = read_bytes(path, min(limit, remaining))
        remaining -= len(data)
        return data

    result = {}
    with os.scandir(requests) as entries:
        for count, item in enumerate(entries, 1):
            if count > MAX_HISTORY_JOBS:
                fail("prior history job limit exceeded")
            previous = requests / item.name
            if previous == current_job:
                continue
            key, evidence = validate_prior_job(root, state, previous, read)
            if key in result:
                fail("conflicting prior committed identity")
            result[key] = evidence
    # Every versioned predecessor must itself be a validated committed record,
    # including the old master which cannot be derived from its public URL.
    edges = {}
    children = {}
    for key, (record, request, _) in result.items():
        activity, index, _ = key
        url = record["prior_pointers"]["print"]
        prior_hash = re.fullmatch(rf"/media/{activity}/print-{index}(?:-({HASH}))?\.png", url)[1]
        parent = (activity, index, prior_hash)
        if parent in children:
            fail("forked committed history")
        children[parent] = key
        if prior_hash is None:
            # Stable predecessors cannot mix a versioned preview or thumb.
            expected = {"print": f"/media/{activity}/print-{index}.png",
                        "preview": f"/media/{activity}/preview-{index}.webp"}
            if index == 1:
                expected["thumb"] = f"/media/{activity}/thumb.webp"
            if record["prior_pointers"] != expected:
                fail("mixed prior slot version")
            continue
        predecessor = (activity, index, prior_hash)
        if predecessor not in result:
            fail("missing committed predecessor")
        earlier = result[predecessor][0]
        if (earlier["pointers"] != record["prior_pointers"]
                or any(earlier["identities"][k] != v for k, v in request["old"].items())):
            fail("committed predecessor identity mismatch")
        edges[key] = predecessor
    for key in edges:
        visited = set()
        while key in edges:
            if key in visited:
                fail("cyclic committed history")
            visited.add(key)
            key = edges[key]
    # Every private identity must correspond to exactly one committed job,
    # except the prospective record during the final pre-commit recheck.
    expected = {(a, str(i), h + ".json") for a, i, h in result}
    if current_job is not None:
        pending = decode(read_bytes(current_job / "intent.json", MAX_MANIFEST))
        record = pending["record"]
        expected.add((record["activity_id"], str(record["page_index"]),
                      record["identities"]["print"]["sha256"] + ".json"))
    seen = set()
    activities = {a for a, _, _ in expected}
    slots = {(a, i) for a, i, _ in expected}
    for activity_dir in state.iterdir():
        if activity_dir.name in {"requests", "staged"}:
            continue
        if activity_dir.name not in activities:
            fail("private identity lacks committed request binding (orphan directory)")
        existing_dir(activity_dir)
        for slot_dir in activity_dir.iterdir():
            if (activity_dir.name, slot_dir.name) not in slots:
                fail("orphan private slot directory")
            existing_dir(slot_dir)
            for record_path in slot_dir.iterdir():
                key = (activity_dir.name, slot_dir.name, record_path.name)
                if key not in expected or len(seen) > MAX_HISTORY_JOBS:
                    fail("private identity lacks committed request binding (orphan)")
                seen.add(key)
    if seen != expected:
        fail("missing private identity record")
    return result


def history_tips(history):
    """Unique terminal record for each slot, independently of catalogue order."""
    tips = {(activity, index, h): record for (activity, index, h), (record, _, _) in history.items()}
    for (activity, index, _), (record, _, _) in history.items():
        prior = re.fullmatch(rf"/media/{activity}/print-{index}(?:-({HASH}))?\.png",
                             record["prior_pointers"]["print"])[1]
        if prior is not None:
            tips.pop((activity, index, prior), None)
    result = {}
    for (activity, index, _), record in tips.items():
        if (activity, index) in result:
            fail("forked committed tips")
        result[activity, index] = record["pointers"]
    return result


def legacy_safe_print(root, activity, index, url):
    """Historical print-only migration; never admit it as a replacement target."""
    if not isinstance(url, str) or "-a4-safe-" not in url:
        return False
    stem = "print" if index is None else f"print-{index}"
    match = re.fullmatch(rf"/media/{re.escape(activity)}/{stem}-a4-safe-({HASH})\.png", url)
    if (not matches(r"[a-z0-9]+(?:-[a-z0-9]+)*", activity) or not match
            or (index is not None and not 1 <= index <= 12) or root is None
            or digest(read_bytes(root / "public" / url[1:])) != match[1]):
        fail("historical A4-safe print identity mismatch")
    return True


def legacy_single_media(root, activity, role, url):
    """Recognize only the two retired single-page content-addressed paths."""
    if not isinstance(url, str) or role not in ("print", "preview"):
        return False
    stem, suffix = ("print-a4", "png") if role == "print" else ("preview", "webp")
    if not re.search(rf"/{stem}-{HASH}", url):
        return False
    match = re.fullmatch(rf"/media/{re.escape(activity)}/{stem}-({HASH})\.{suffix}", url)
    if (not matches(r"[a-z0-9]+(?:-[a-z0-9]+)*", activity) or not match or root is None
            or digest(read_bytes(root / "public" / url[1:])) != match[1]):
        fail("historical single media identity mismatch")
    return True


def verify_current_tips(catalog, history, *, require_all=False, root=None):
    """Check current pointer identity, not equality with old catalogue snapshots.

    Historic slot_identity remains usable for old receipts. Absent archived
    entries require the independent lifecycle verifier, never an inferred tip.
    """
    tips = history_tips(history)
    for entry in catalog:
        activity = entry["id"]
        pages = entry.get("pages")
        if not isinstance(pages, list):
            if any(a == activity for a, _ in tips):
                fail("current activity lost replacement slots")
            legacy = {
                "print": legacy_safe_print(root, activity, None, entry.get("print"))
                         or legacy_single_media(root, activity, "print", entry.get("print")),
                "preview": legacy_single_media(root, activity, "preview", entry.get("preview")),
            }
            if any(isinstance(entry.get(k), str) and re.search(rf"-{HASH}\.(?:png|webp)", entry[k])
                   for k in ("print", "preview", "thumb") if not legacy.get(k)):
                fail("current version lacks committed tip")
            continue
        if not pages or not isinstance(pages[0], dict) or any(
                entry.get(k) != pages[0].get(k) for k in ("print", "preview")):
            fail("first-page aliases mismatch")
        has_history = any(a == activity for a, _ in tips)
        for index, page in enumerate(pages, 1):
            if not isinstance(page, dict):
                fail("invalid current page")
            pointers = {k: page.get(k) for k in ("print", "preview")}
            if index == 1:
                pointers["thumb"] = entry.get("thumb")
            tip = tips.pop((activity, index), None)
            if tip is not None:
                if pointers != tip:
                    fail("current slot is not the committed tip")
            else:
                legacy = legacy_safe_print(root, activity, index, pointers["print"])
                if legacy and (has_history or pointers["preview"] != f"/media/{activity}/preview-{index}.webp"
                               or (index == 1 and pointers["thumb"] != f"/media/{activity}/thumb.webp")):
                    fail("historical A4-safe print is not an unversioned slot")
                if any(isinstance(v, str) and re.search(rf"-{HASH}\.(?:png|webp)$", v)
                       for k, v in pointers.items() if k != "print" or not legacy):
                    fail("current version lacks committed tip")
    if require_all and tips:
        fail("history without current activity; lifecycle verification required")
    if any(a in {e["id"] for e in catalog} for a, _ in tips):
        fail("current activity lost replacement slots")


def media_file(root, activity, slot, role, url, *, read=None):
    if read is None:
        read = read_bytes
    suffix = "png" if role == "print" else "webp"
    stem = role if role == "thumb" else f"{role}-{slot}"
    pattern = rf"/media/{activity}/{stem}(?:-({HASH}))?\.{suffix}"
    if not matches(pattern, url):
        fail("invalid exact media pointer")
    match = re.fullmatch(pattern, url)
    data = read(root / "public" / url[1:])
    if match[1] and digest(data) != match[1]:
        fail("media hash mismatch")
    return data, match[1]


def slot_identity(root, state, activity, index, page, thumb_url, *, history=None, read=None):
    if read is None:
        read = read_bytes
    if not isinstance(page, dict) or "print" not in page or "preview" not in page:
        fail("invalid page")
    printed, ph = media_file(root, activity, index, "print", page["print"], read=read)
    preview, vh = media_file(root, activity, index, "preview", page["preview"], read=read)
    if bool(ph) != bool(vh):
        fail("mixed version within a slot")
    result = {"print": identity(printed), "preview": identity(preview)}
    if index == 1:
        thumb, th = media_file(root, activity, 1, "thumb", thumb_url, read=read)
        if bool(ph) != bool(th):
            fail("inconsistent first-page thumb version")
        result["thumb"] = identity(thumb)
    if ph:
        record = decode(read(state / activity / str(index) / f"{ph}.json", MAX_MANIFEST))
        validate_record(record, activity, index, ph)
        if record["pointers"] != {"print": page["print"], "preview": page["preview"],
                                  **({"thumb": thumb_url} if index == 1 else {})}:
            fail("invalid private identity record")
        key = (activity, index, ph)
        if history is None:
            history = scan_history(root, state, existing_dir(state / "requests"))
        if key not in history or history[key][0] != record:
            fail("private identity lacks committed request binding")
        source_name = record["source_filename"]
    else:
        source_name = f"source-{index}.png"
    source = read(root / "originals" / activity / source_name)
    result["master"] = identity(source)
    if ph and record["identities"] != result:
        fail("private identity mismatch")
    return result


def image_bytes(image, fmt, **options):
    output = io.BytesIO()
    image.save(output, format=fmt, **options)
    return output.getvalue()


def derivatives(source, *, include_thumb):
    # A single bounded byte snapshot is the source of validation and derivation.
    # Check PNG signature/IHDR geometry before allowing Pillow to decode pixels.
    if (len(source) < 33 or source[:8] != b"\x89PNG\r\n\x1a\n"
            or source[8:16] != b"\x00\x00\x00\rIHDR"
            or (int.from_bytes(source[16:20], "big"), int.from_bytes(source[20:24], "big"))
            not in {master.TARGET_SIZE, master.LANDSCAPE_TARGET_SIZE}):
        fail("invalid prepared PNG header")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(source)) as checked:
            if (checked.format != "PNG" or checked.mode != "RGB"
                    or getattr(checked, "n_frames", 1) != 1 or "transparency" in checked.info
                    or checked.getexif().get(274, 1) != 1):
                fail("invalid prepared PNG")
        with Image.open(io.BytesIO(source)) as checked:
            checked.verify()
        with Image.open(io.BytesIO(source)) as checked:
            checked.load()
            # Same exact A4/white margin/DPI predicates as validate_print_master.
            dpi = master.read_dpi(checked)
            if (not master.border_is_exact_white(checked)
                    or not master.safe_margin_is_exact_white(checked)
                    or dpi is None or any(abs(v - 300.0) > 1.0 for v in dpi)):
                fail("invalid prepared print master")
            image = checked.convert("RGBA")
            image.info["dpi"] = checked.info["dpi"]
    printed = importer.build_print_image(image)
    options = {"lossless": True, "quality": 100, "method": importer.WEBP_METHOD}
    data = {
        "master": source,
        "print": image_bytes(printed, "PNG", optimize=True, dpi=printed.info["dpi"]),
        "preview": image_bytes(importer.watermark_preview(importer.resized_copy(image, importer.PREVIEW_MAX_WIDTH)),
                               "WEBP", **options),
    }
    if include_thumb:
        data["thumb"] = image_bytes(importer.resized_copy(image, importer.THUMB_MAX_WIDTH), "WEBP", **options)
    for role, raw in data.items():
        with Image.open(io.BytesIO(raw)) as decoded:
            decoded.load()
            if decoded.format != ("PNG" if role in {"master", "print"} else "WEBP"):
                fail("generated format mismatch")
            if role == "print" and (decoded.size != printed.size
                    or ImageChops.difference(decoded.convert("RGB"), printed).getbbox() is not None):
                fail("generated print mismatch")
    return data


def replace_page(root, request_id, *, approved_manifest_sha256, eligible_ids):
    """Isolated source core; eligibility and confirmation are trusted caller inputs.

    This module has no shipped adapter. It owns the actual flock for the whole
    transaction; the future host integration must not double-acquire it.
    """
    root = Path(root).absolute()
    if root == Path("/srv/coloring-pages-content") or Path("/srv/coloring-pages-content") in root.parents:
        fail("production adapter is not implemented")
    if not matches(REQUEST, request_id) or not matches(HASH, approved_manifest_sha256):
        fail("invalid confirmation binding")
    existing_dir(root)
    with publication_lock(root) as check_lock:
        def isolated_check():
            check_lock()
            # This legacy isolated entry has no coordinator authority. Once the
            # shared namespace exists, only the bound fixture worker may enter.
            if present(root / "state/drive-ingest/.page-replacement-reservations"):
                fail("coordinated reservation requires bound fixture dispatch")
        isolated_check()
        return _replace_locked(root, request_id, approved_manifest_sha256, eligible_ids, isolated_check)


def _replace_locked(root, request_id, approved_manifest_sha256, eligible_ids, check_lock):
    state = existing_dir(root / "state/activity-page-replacement")
    requests = existing_dir(state / "requests")
    staged = existing_dir(state / "staged")
    manifest = read_bytes(staged / f"{request_id}.json", MAX_MANIFEST)
    if digest(manifest) != approved_manifest_sha256:
        fail("confirmation does not bind manifest")
    request = decode(manifest)
    validate_request(request, request_id)
    activity, index = request["activity_id"], request["page_index"]
    if activity in EXCLUDED or activity not in eligible_ids:
        fail("activity not eligible")
    archive = existing_dir(root / "state/admin-publish/archive")
    if present(archive / f"{activity}.json"):
        fail("archived activity")
    job = requests / request_id
    if present(job):
        fail("request already attempted; reconcile read-only")
    history = scan_history(root, state, requests)
    catalog_path = root / "public/catalog.json"
    old_raw = read_bytes(catalog_path, MAX_CATALOG)
    if digest(old_raw) != request["catalog_sha256"]:
        fail("stale catalogue")
    registries = {name: root / f"public/{name}.json" for name in ("categories", "topics")}
    def check_registries():
        for name, path in registries.items():
            if digest(read_bytes(path, MAX_MANIFEST)) != request[f"{name}_sha256"]:
                fail("stale registry")
    check_registries()
    categories, category_digest = importer.read_registry(registries["categories"])
    topics, topic_digest = importer.read_topics_registry(registries["topics"])
    if category_digest != request["categories_sha256"] or topic_digest != request["topics_sha256"]:
        fail("registry identity changed")
    catalog = decode(old_raw)
    if not isinstance(catalog, list) or any(not isinstance(e, dict) or not isinstance(e.get("id"), str) for e in catalog):
        fail("invalid catalogue")
    ids = [e["id"] for e in catalog]
    if len(set(ids)) != len(ids) or activity not in ids:
        fail("missing or duplicate activity")
    verify_current_tips(catalog, history, require_all=True, root=root)
    position = ids.index(activity)
    entry = catalog[position]
    importer.validate_metadata(entry, frozenset(v["id"] for v in categories["categories"]),
                               {v["id"]: v["kind"] for v in topics["topics"]})
    pages = entry.get("pages")
    if not isinstance(pages, list) or not 2 <= len(pages) <= 12 or index > len(pages):
        fail("unsupported page count or slot")
    if (not isinstance(pages[0], dict) or entry.get("preview") != pages[0].get("preview")
            or entry.get("print") != pages[0].get("print")):
        fail("first-page aliases mismatch")
    def current_identities(validated_history):
        return [slot_identity(root, state, activity, n, page, entry.get("thumb"),
                              history=validated_history)
                for n, page in enumerate(pages, 1)]

    old_ids = current_identities(history)
    old = old_ids[index - 1]
    if any(old[k] != value for k, value in request["old"].items()):
        fail("old identity changed")
    source_path = root / "inbox" / f"replacement-{request_id}-{activity}-{index}.png"
    source = read_bytes(source_path)
    if identity(source) != request["prepared"]:
        fail("prepared identity mismatch")
    data = derivatives(source, include_thumb=index == 1)
    new_ids = {k: identity(v) for k, v in data.items()}
    if any(not valid_identity(value) for value in new_ids.values()):
        fail("generated asset exceeds identity bounds")

    def revalidate(label, *, current_job=None, reserve_bytes=0):
        check_registries()
        if scan_history(root, state, requests, current_job=current_job,
                        reserve_bytes=reserve_bytes) != history:
            fail("committed history drift")
        if current_identities(history) != old_ids:
            fail(f"old media drift before {label}")
        if (read_bytes(source_path) != source
                or read_bytes(staged / f"{request_id}.json", MAX_MANIFEST) != manifest
                or present(archive / f"{activity}.json")):
            fail(f"source, manifest or archive drift before {label}")
        check_lock()
        if read_bytes(catalog_path, MAX_CATALOG) != old_raw:
            fail(f"catalogue drift before {label}")

    if new_ids == old:
        revalidate("no-change")
        return {"status": "NO_CHANGE"}
    if len(history) >= MAX_HISTORY_JOBS:
        fail("prior history job limit exceeded")
    if new_ids["print"] == old["print"]:
        fail("print identity collision")
    names = {
        "master": f"source-{index}-{new_ids['master']['sha256']}.png",
        "print": f"print-{index}-{new_ids['print']['sha256']}.png",
        "preview": f"preview-{index}-{new_ids['preview']['sha256']}.webp",
    }
    if index == 1:
        names["thumb"] = f"thumb-{new_ids['thumb']['sha256']}.webp"
    destinations = {k: root / ("originals" if k == "master" else "public/media") / activity / v
                    for k, v in names.items()}
    pointers = {k: f"/media/{activity}/{v}" for k, v in names.items() if k != "master"}
    record_dir = state / activity / str(index)
    record_path = record_dir / f"{new_ids['print']['sha256']}.json"
    if present(record_path):
        fail("historical identity collision")
    for role, path in destinations.items():
        existing_dir(path.parent)
        if present(path) and read_bytes(path) != data[role]:
            fail("immutable asset collision")
    candidate = copy.deepcopy(catalog)
    target = candidate[position]
    target["pages"][index - 1].update({k: pointers[k] for k in ("preview", "print")})
    if index == 1:
        target.update(pointers)
    new_raw = encoded(candidate)
    if len(new_raw) > MAX_CATALOG:
        fail("candidate catalogue too large")
    catalog_tmp = catalog_path.parent / f".catalog.replacement-{request_id}.tmp"
    if present(catalog_tmp):
        fail("candidate catalogue already exists")
    info = catalog_path.lstat()
    if info.st_uid != os.geteuid() or info.st_gid != os.getegid() or info.st_mode & 0o777 != 0o644:
        fail("unsupported catalogue ownership or mode")
    record = {"activity_id": activity, "page_index": index, "request_id": request_id,
              "pointers": pointers, "identities": new_ids,
              "source_filename": names["master"],
              "prior_pointers": {**{k: pages[index - 1][k] for k in ("print", "preview")},
                                 **({"thumb": entry["thumb"]} if index == 1 else {})},
              "prior_catalog_sha256": digest(old_raw)}
    intent = {"manifest_sha256": approved_manifest_sha256, "request": request,
              "record": record, "old_catalog_sha256": digest(old_raw),
              "candidate_catalog_sha256": digest(new_raw)}
    validate_record(record, activity, index, new_ids["print"]["sha256"])
    if len(encoded(record)) > MAX_MANIFEST or len(encoded(intent)) > MAX_MANIFEST:
        fail("private evidence exceeds manifest bounds")
    restored = copy.deepcopy(candidate)
    restored[position]["pages"][index - 1].update(
        {k: entry["pages"][index - 1][k] for k in ("preview", "print")})
    if index == 1:
        restored[position].update({k: entry[k] for k in ("preview", "print", "thumb")})
    if restored != catalog or decode(new_raw) != candidate:
        fail("unexpected catalogue diff")
    result = {"status": "COMMITTED_LOCAL_ONLY", "catalog_sha256": digest(new_raw)}
    # Reserve exactly the bytes that validate_prior_job will read for this job:
    # five JSON evidence files plus the identity record, both copies of new
    # assets, preceding public media, and the stable original if applicable.
    future_reads = (len(encoded(intent)) + len(encoded(result)) + len(manifest)
                    + len(old_raw) + len(new_raw) + len(encoded(record))
                    + 2 * sum(len(raw) for raw in data.values())
                    + sum(value["size_bytes"] for role, value in old.items()
                          if role != "master"))
    if record["prior_pointers"]["print"] == f"/media/{activity}/print-{index}.png":
        future_reads += old["master"]["size_bytes"]
    revalidate("intent", reserve_bytes=future_reads)
    if present(job):
        fail("request already attempted; reconcile read-only")
    # Intent and complete staged files precede immutable installation. No cleanup
    # or second execution after this boundary, even if the old catalogue survives.
    os.mkdir(job, 0o700)
    sync_dir(requests)
    write_new(job / "intent.json", encoded(intent))
    write_new(job / "manifest.json", manifest)
    for role, raw in data.items():
        write_new(job / names[role], raw)
    write_new(job / "old_catalog.json", old_raw)
    write_new(job / "catalog.json", new_raw)
    mkdir_private(state / activity)
    mkdir_private(record_dir)
    for role, path in destinations.items():
        if not present(path):
            write_new(path, data[role], 0o600 if role == "master" else 0o644)
        elif read_bytes(path) != data[role]:
            fail("immutable asset collision")
    write_new(record_path, encoded(record))
    write_new(catalog_tmp, new_raw, 0o644)
    if any(read_bytes(path) != data[k] for k, path in destinations.items()):
        fail("candidate media drift before commit")
    if read_bytes(catalog_tmp, MAX_CATALOG) != new_raw:
        fail("candidate catalogue drift")
    if (read_bytes(record_path, MAX_MANIFEST) != encoded(record)
            or read_bytes(job / "intent.json", MAX_MANIFEST) != encoded(intent)
            or read_bytes(job / "manifest.json", MAX_MANIFEST) != manifest
            or read_bytes(job / "old_catalog.json", MAX_CATALOG) != old_raw
            or read_bytes(job / "catalog.json", MAX_CATALOG) != new_raw
            or any(read_bytes(job / names[k]) != v for k, v in data.items())):
        fail("candidate private evidence drift")
    revalidate("commit", current_job=job, reserve_bytes=future_reads)
    # Sole reference commit. Any exception here or later is possibly committed.
    try:
        os.replace(catalog_tmp, catalog_path)
        sync_dir(catalog_path.parent)
        if read_bytes(catalog_path, MAX_CATALOG) != new_raw:
            fail("committed catalogue mismatch")
        write_new(job / "committed.json", encoded(result))
    except Exception as exc:
        raise ReplacementError("possibly committed; reconcile read-only") from exc
    return result
