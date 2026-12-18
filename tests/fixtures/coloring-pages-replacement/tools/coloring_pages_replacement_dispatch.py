"""Unshipped actual-image worker for the pinned RPi5 synthetic reservation protocol.

No CLI, installed operator, production root or runtime capability. The caller
must independently pin the complete worker identity and coordinator binding.
The exact counterpart modules are supplied by reviewed fixture source.
"""
import os
import stat
from pathlib import Path

import coloring_pages_replacement_writer as writer
import coloring_pages_replacement_reservation_v1 as reservation
import coloring_pages_replacement_publication_v1 as publication

COUNTERPART = "a39725bd3fec30ba2fa4ff97e39009956c6f0de2"
COUNTERPART_PINS = {
    "coloring_pages_replacement_reservation_v1.py": "8312d6917f4330a572ac7a1476d2478324d7b855dc1c102822feca83f1544955",
    "coloring_pages_replacement_publication_v1.py": "97e79b7736b0c4a107b7e5bde4ecedb8f267bc53b01c3fa23f3eef99d944cb39",
}
LEDGER = "state/activity-page-replacement"
ADMIN = "state/admin-publish/page-replacements"
START = "staging/worker-start.json"
RESULT = "staging/worker-result.json"
SOURCE_FILES = (
    "coloring_pages_replacement_dispatch.py",
    "coloring_pages_replacement_writer.py",
    "coloring-pages-import",
    "coloring-pages-print-master",
    "coloring_pages_categories.py",
    "coloring_pages_topics.py",
)


def require(condition, message):
    if not condition:
        writer.fail(message)


def source_identity():
    """SHA-256 of canonical name -> raw SHA-256 map of all local worker source."""
    tool_dir = Path(__file__).resolve().parent
    require(Path(writer.__file__).resolve().parent == tool_dir, "writer source location")
    require(Path(writer.importer.__file__).resolve() == tool_dir / "coloring-pages-import"
            and Path(writer.master.__file__).resolve() == tool_dir / "coloring-pages-print-master",
            "helper source location")
    result = {name: writer.digest((tool_dir / name).read_bytes()) for name in SOURCE_FILES}
    for module in (reservation, publication):
        path = Path(module.__file__).resolve()
        value = writer.digest(path.read_bytes())
        require(COUNTERPART_PINS.get(path.name) == value, "counterpart source pin drift")
        result[path.name] = value
    require(set(result) == set(SOURCE_FILES) | set(COUNTERPART_PINS), "source coverage")
    return writer.digest(publication.canonical(result))


def _private_directory(root, relative):
    path = root / relative
    writer.existing_dir(path)
    info = path.lstat()
    require(stat.S_IMODE(info.st_mode) == 0o700
            and (info.st_uid, info.st_gid) == (os.geteuid(), os.getegid()),
            "unsafe private fixture directory")


def execute_fixture(root, *, expected_binding, expected_plan_sha256,
                    expected_writer_sha256, eligible_ids):
    """Independently acquire the same existing lock; consume one dispatch only.

    The expected binding and both hashes are trusted source-level caller inputs,
    not authority supplied by a request/manifest. No host lock is passed in.
    A worker-start record is the existing durable once-only dispatch evidence,
    not another reservation or a replacement for the kernel flock.
    """
    root = Path(root).absolute()
    lock = root / "state/drive-ingest/.lock"
    require(publication.fixture_root_for_lock(lock) == root, "fixture root mismatch")
    reservation.validate_binding(expected_binding)
    require(writer.matches(writer.HASH, expected_plan_sha256)
            and writer.matches(writer.HASH, expected_writer_sha256)
            and source_identity() == expected_writer_sha256, "worker source or plan pin")
    binding = expected_binding
    token, activity, index = (binding[k] for k in ("request_id", "activity_id", "page_index"))
    require(type(eligible_ids) is frozenset and eligible_ids == frozenset({activity}),
            "fixture eligibility")
    _private_directory(root, LEDGER)
    _private_directory(root, "staging")
    _private_directory(root, f"{ADMIN}/{token}")
    for alternate in ("reservations", reservation.ROOT_NAME, "reservation"):
        require(not writer.present(root / LEDGER / alternate), "alternate reservation location")

    with reservation.locked_store(lock, os.geteuid(), os.getegid()) as store:
        require(store.root == root / "state/drive-ingest" / reservation.ROOT_NAME,
                "reservation layout mismatch")
        records = store.history()
        current = records[-1]
        require(current["binding"] == binding and current["phase"] == "DISPATCH_INTENT"
                and current["evidence"]["dispatch_sha256"] == expected_plan_sha256,
                "dispatch intent mismatch")
        require(not writer.present(root / START) and not writer.present(root / RESULT),
                "dispatch already attempted")
        require(not writer.present(store.root / token), "retained request collision")
        state = root / LEDGER
        require(not writer.present(state / "requests" / token), "writer request already attempted")
        require(not writer.present(root / "staging/termination.json")
                and not writer.present(root / "staging/result-catalog.json"),
                "prior termination or result evidence")

        # Keep a bounded snapshot of every fixed input that the coordinator
        # binds to dispatch. The core independently checks media, history,
        # catalogue, registries and its staged inputs before each commit.
        snapshots = {}

        def remember(relative, limit, *, private=True):
            path = root / relative
            raw = publication.read_fixed(root, relative, limit)
            info = path.lstat()
            if private:
                require(stat.S_IMODE(info.st_mode) == 0o600, "private evidence mode")
            snapshots[relative] = (limit, writer.identity(raw), info.st_dev, info.st_ino,
                                   info.st_mode, info.st_uid, info.st_gid)
            return raw

        plan_raw = remember("staging/plan.json", publication.MAX_PLAN)
        plan = writer.decode(plan_raw)
        require(type(plan) is dict and set(plan) == publication.PLAN_KEYS | {"confirmation_sha256"}
                and plan["request_id"] == token and plan["manifest_sha256"] == binding["manifest_sha256"]
                and all(writer.matches(writer.HASH, plan[k])
                        for k in set(plan) - {"request_id", "old_media"})
                and plan_raw == publication.canonical(plan)
                and writer.digest(plan_raw) == expected_plan_sha256, "dispatch plan mismatch")
        manifest_raw = remember("staging/manifest.json", writer.MAX_MANIFEST)
        manifest = writer.decode(manifest_raw)
        writer.validate_request(manifest, token)
        require(manifest_raw == writer.encoded(manifest)
                and writer.digest(manifest_raw) == binding["manifest_sha256"]
                and all(manifest[k] == binding[k] for k in
                        ("request_id", "activity_id", "page_index", "catalog_sha256"))
                and manifest["prepared"] == {"sha256": binding["prepared_sha256"],
                                             "size_bytes": binding["prepared_bytes"]},
                "manifest reservation binding mismatch")
        staged = f"{LEDGER}/staged/{token}.json"
        inbox = f"inbox/replacement-{token}-{activity}-{index}.png"
        require(remember(staged, writer.MAX_MANIFEST) == manifest_raw, "staged manifest mismatch")
        prepared = remember(inbox, writer.MAX_FILE)
        require(writer.identity(prepared) == manifest["prepared"]
                and remember(f"{ADMIN}/{token}/prepared.png", writer.MAX_FILE) == prepared,
                "prepared identity mismatch")
        old_raw = remember("staging/old-catalog.json", writer.MAX_CATALOG)
        require(writer.digest(old_raw) == binding["catalog_sha256"]
                and publication.read_fixed(root, "public/catalog.json", writer.MAX_CATALOG) == old_raw,
                "stale catalogue")
        selected = [entry for entry in publication.parse_catalog(old_raw) if entry["id"] == activity]
        require(len(selected) == 1, "target absent")
        entry = selected[0]
        paths = publication.slot_paths(entry)
        require(index <= len(entry["pages"]) and activity not in writer.EXCLUDED
                and not writer.present(root / "state/admin-publish/archive" / f"{activity}.json"),
                "target ineligible")
        history = writer.scan_history(root, state, writer.existing_dir(state / "requests"))
        # The frozen coordinator accepts a single synthetic execution only.
        require(not history, "single coordinated execution fixture requires empty prior history")
        slots = [writer.slot_identity(root, state, activity, n, page, entry["thumb"], history=history)
                 for n, page in enumerate(entry["pages"], 1)]
        require(sum(v["size_bytes"] for slot in slots for v in slot.values())
                <= publication.MAX_MEDIA_TOTAL
                and {k: slots[index - 1][k] for k in manifest["old"]} == manifest["old"],
                "old slot identity mismatch")
        for name in ("categories", "topics"):
            raw = remember(f"public/{name}.json", writer.MAX_MANIFEST, private=False)
            require(writer.digest(raw) == manifest[f"{name}_sha256"], "registry identity mismatch")
        admin_raw = remember(f"{ADMIN}/{token}/request.json", writer.MAX_MANIFEST)
        record = {k: manifest[k] for k in ("request_id", "activity_id", "page_index", "catalog_sha256")}
        record.update(state="DISPATCHING", old_preview=entry["pages"][index - 1]["preview"],
                      manifest=manifest)
        require(writer.decode(admin_raw) == record, "ADMIN confirmation mismatch")
        confirmation = {"schema": "fixture-admin-confirmation-v1", "binding": binding,
                        "record": record, "slots": slots,
                        "history_sha256": writer.digest(publication.canonical([])),
                        "writer_source_sha256": expected_writer_sha256}
        confirmation_raw = remember("staging/confirmation.json", publication.MAX_PLAN)
        require(confirmation_raw == publication.canonical(confirmation)
                and writer.digest(confirmation_raw) == plan["confirmation_sha256"],
                "confirmation binding mismatch")
        require(type(plan["old_media"]) is dict and set(plan["old_media"]) == set(paths),
                "old media coverage")
        budget = publication.MAX_MEDIA_TOTAL
        for url, content_hash in paths.items():
            raw = remember("public" + url, min(writer.MAX_FILE, budget), private=False)
            budget -= len(raw)
            require(plan["old_media"][url] == publication.fixture_identity(raw)
                    and type(plan["old_media"][url]["bytes"]) is int
                    and (content_hash is None or content_hash == writer.digest(raw)),
                    "retained media identity mismatch")
        for relative, key, limit in (
            ("staging/prior.xml", "prior_sitemap_sha256", publication.MAX_BYTES),
            ("staging/candidate.xml", "candidate_sitemap_sha256", publication.MAX_BYTES),
            ("staging/generator.py", "generator_sha256", 100_000),
        ):
            raw = remember(relative, limit, private=relative == "staging/prior.xml")
            require(writer.digest(raw) == plan[key], "publication input binding mismatch")
            if relative == "staging/prior.xml":
                require(remember("public/sitemap.xml", limit, private=False) == raw,
                        "prior sitemap mismatch")

        def check(*, result_absent=True):
            store.check()
            require(store.history() == records and source_identity() == expected_writer_sha256,
                    "reservation or source drift")
            require(not writer.present(store.root / token), "retained request collision")
            require(not result_absent or not writer.present(root / RESULT), "result already exists")
            for relative, previous in snapshots.items():
                limit = previous[0]
                raw = publication.read_fixed(root, relative, limit)
                info = (root / relative).lstat()
                require((limit, writer.identity(raw), info.st_dev, info.st_ino,
                         info.st_mode, info.st_uid, info.st_gid) == previous,
                        "bound evidence drift")
            store.check()

        check()
        # O_EXCL and fsync under the actual flock; a failed/ambiguous worker
        # leaves its start evidence even if it did not create a writer job.
        start_raw = publication.canonical({"binding": binding, "plan_sha256": expected_plan_sha256})
        publication.write_once(root / START, start_raw)
        require(remember(START, publication.MAX_PLAN) == start_raw, "worker start drift")
        result = writer._replace_locked(root, token, binding["manifest_sha256"], eligible_ids, check)
        check()
        if result == {"status": "NO_CHANGE"}:
            require(not writer.present(state / "requests" / token)
                    and publication.read_fixed(root, "public/catalog.json", writer.MAX_CATALOG) == old_raw,
                    "no-change result drift")
        else:
            committed = publication.read_fixed(root, "public/catalog.json", writer.MAX_CATALOG)
            require(result == {"status": "COMMITTED_LOCAL_ONLY", "catalog_sha256": writer.digest(committed)}
                    and publication.read_fixed(root, f"{LEDGER}/requests/{token}/committed.json",
                                               writer.MAX_MANIFEST) == writer.encoded(result),
                    "commit receipt mismatch")
        result_raw = writer.encoded(result)
        publication.write_once(root / RESULT, result_raw)
        check(result_absent=False)
        require(publication.read_fixed(root, RESULT, writer.MAX_MANIFEST) == result_raw,
                "worker result drift")
        return result
