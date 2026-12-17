"""Read-only subset of the unshipped coloring-pages replacement writer."""
import hashlib
import json
import os
import re
import stat

MAX_FILE = 32 * 1024 * 1024
MAX_CATALOG = 32 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
MAX_HISTORY_JOBS = 64
MAX_HISTORY_BYTES = 512 * 1024 * 1024
HASH = r"[0-9a-f]{64}"
ID = r"[0-9]{7}"
REQUEST = r"[0-9a-f]{32}"

class ReplacementError(ValueError):
    """Fail closed; a post-intent failure must not be retried."""


def fail(message):
    raise ReplacementError(message)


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
    for key, (record, request, _) in result.items():
        activity, index, _ = key
        url = record["prior_pointers"]["print"]
        prior_hash = re.fullmatch(rf"/media/{activity}/print-{index}(?:-({HASH}))?\.png", url)[1]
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
    return result


def media_file(root, activity, slot, role, url):
    suffix = "png" if role == "print" else "webp"
    stem = role if role == "thumb" else f"{role}-{slot}"
    pattern = rf"/media/{activity}/{stem}(?:-({HASH}))?\.{suffix}"
    if not matches(pattern, url):
        fail("invalid exact media pointer")
    match = re.fullmatch(pattern, url)
    data = read_bytes(root / "public" / url[1:])
    if match[1] and digest(data) != match[1]:
        fail("media hash mismatch")
    return data, match[1]


def slot_identity(root, state, activity, index, page, thumb_url, *, history=None):
    if not isinstance(page, dict) or "print" not in page or "preview" not in page:
        fail("invalid page")
    printed, ph = media_file(root, activity, index, "print", page["print"])
    preview, vh = media_file(root, activity, index, "preview", page["preview"])
    if bool(ph) != bool(vh):
        fail("mixed version within a slot")
    result = {"print": identity(printed), "preview": identity(preview)}
    if index == 1:
        thumb, th = media_file(root, activity, 1, "thumb", thumb_url)
        if bool(ph) != bool(th):
            fail("inconsistent first-page thumb version")
        result["thumb"] = identity(thumb)
    if ph:
        record = decode(read_bytes(state / activity / str(index) / f"{ph}.json", MAX_MANIFEST))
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
    source = read_bytes(root / "originals" / activity / source_name)
    result["master"] = identity(source)
    if ph and record["identities"] != result:
        fail("private identity mismatch")
    return result
