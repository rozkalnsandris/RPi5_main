"""Bound replacement worker with distinct fixture and fixed-root runtime admission.

Only the trusted coordinator may supply the exact source, plan and checkpoint.
Both paths independently acquire the existing inode and consume dispatch once.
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
    "coloring_pages_replacement_publication_v1.py": "f709b94091b19aab16c58fecb20da8517c9d63cd95724cde24ff779cfeb459b3",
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


def source_identity(*, v2=False, production=False):
    """SHA-256 of canonical name -> raw SHA-256 map of all local worker source."""
    tool_dir = Path(__file__).resolve().parent
    require(Path(writer.__file__).resolve().parent == tool_dir, "writer source location")
    require(Path(writer.importer.__file__).resolve() == tool_dir / "coloring-pages-import"
            and Path(writer.master.__file__).resolve() == tool_dir / "coloring-pages-print-master",
            "helper source location")
    sources = SOURCE_FILES + (("coloring_pages_replacement_history_v2.py",) if v2 else ())
    if production:
        require(v2, "production requires v2")
        import coloring_pages_replacement_runtime as runtime
        require(Path(runtime.__file__).resolve().parent == tool_dir,
                "runtime source location")
        sources += ("coloring_pages_replacement_runtime.py", "coloring-pages-replacement")
    result = {name: writer.digest((tool_dir / name).read_bytes()) for name in sources}
    for module in (reservation, publication):
        path = Path(module.__file__).resolve()
        require(not production or path.parent == tool_dir, "installed shared module location")
        value = writer.digest(path.read_bytes())
        require(COUNTERPART_PINS.get(path.name) == value, "counterpart source pin drift")
        result[path.name] = value
    require(set(result) == set(sources) | set(COUNTERPART_PINS), "source coverage")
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
    return _execute_fixture(root, expected_binding=expected_binding,
                            expected_plan_sha256=expected_plan_sha256,
                            expected_writer_sha256=expected_writer_sha256,
                            eligible_ids=eligible_ids)


def execute_fixture_v2(root, *, expected_binding, expected_plan_sha256,
                       expected_writer_sha256, eligible_ids, expected_prefix_sha256):
    """Explicit synthetic v2 admission; no legacy stage or implicit migration."""
    require(writer.matches(writer.HASH, expected_prefix_sha256), "invalid retained prefix pin")
    return _execute_fixture(root, expected_binding=expected_binding,
                            expected_plan_sha256=expected_plan_sha256,
                            expected_writer_sha256=expected_writer_sha256,
                            eligible_ids=eligible_ids,
                            expected_prefix_sha256=expected_prefix_sha256)


def execute_production_v2(*, expected_binding, expected_plan_sha256,
                          expected_writer_sha256, eligible_ids, expected_prefix_sha256,
                          expected_lock):
    """Fixed root and independently acquired lock; no unbound runtime entry."""
    import coloring_pages_replacement_runtime as runtime
    require(writer.matches(writer.HASH, expected_prefix_sha256), "invalid retained prefix pin")
    runtime.validate_expected(expected_lock)
    return _execute_bound(runtime.ROOT, expected_binding=expected_binding,
                          expected_plan_sha256=expected_plan_sha256,
                          expected_writer_sha256=expected_writer_sha256,
                          eligible_ids=eligible_ids, expected_prefix_sha256=expected_prefix_sha256,
                          production_lock=expected_lock)


def _execute_fixture(root, **kwargs):
    # No production parameter is accepted by the public fixture entry points.
    return _execute_bound(root, **kwargs)


def _execute_bound(root, *, expected_binding, expected_plan_sha256,
                   expected_writer_sha256, eligible_ids, expected_prefix_sha256=None,
                   production_lock=None):
    v2 = expected_prefix_sha256 is not None
    if v2:
        import coloring_pages_replacement_history_v2 as retained
        require(Path(retained.__file__).resolve() == Path(__file__).resolve().with_name(
            "coloring_pages_replacement_history_v2.py"), "retained verifier source location")
    root = Path(root).absolute()
    lock = root / "state/drive-ingest/.lock"
    production = production_lock is not None
    if production:
        import coloring_pages_replacement_runtime as runtime
        require(v2 and root == runtime.ROOT and lock == runtime.LOCK,
                "production root mismatch")
        runtime.validate_expected(production_lock)
        lock_context = runtime.locked_production_store(production_lock)
        admin_dir = runtime.ADMIN_EVIDENCE
        confirmation_schema = runtime.CONFIRMATION_SCHEMA
    else:
        require(publication.fixture_root_for_lock(lock) == root, "fixture root mismatch")
        lock_context = reservation.locked_store(lock, os.geteuid(), os.getegid())
        admin_dir = ADMIN
        confirmation_schema = "fixture-admin-confirmation-v2" if v2 else "fixture-admin-confirmation-v1"
    reservation.validate_binding(expected_binding)
    require(writer.matches(writer.HASH, expected_plan_sha256)
            and writer.matches(writer.HASH, expected_writer_sha256)
            and source_identity(v2=v2, production=production) == expected_writer_sha256, "worker source or plan pin")
    binding = expected_binding
    token, activity, index = (binding[k] for k in ("request_id", "activity_id", "page_index"))
    require(type(eligible_ids) is frozenset and eligible_ids == frozenset({activity}),
            "fixture eligibility")
    _private_directory(root, LEDGER)
    _private_directory(root, "staging")
    stage = f"staging/{token}" if v2 else "staging"
    _private_directory(root, stage)
    start, result_path = f"{stage}/worker-start.json", f"{stage}/worker-result.json"
    _private_directory(root, f"{admin_dir}/{token}")
    for alternate in ("reservations", reservation.ROOT_NAME, "reservation"):
        require(not writer.present(root / LEDGER / alternate), "alternate reservation location")

    with lock_context as store:
        require(store.root == root / "state/drive-ingest" / reservation.ROOT_NAME,
                "reservation layout mismatch")
        records = store.history()
        current = records[-1]
        require(current["binding"] == binding and current["phase"] == "DISPATCH_INTENT"
                and current["evidence"]["dispatch_sha256"] == expected_plan_sha256,
                "dispatch intent mismatch")
        require(not writer.present(root / start) and not writer.present(root / result_path),
                "dispatch already attempted")
        require(not writer.present(store.root / token), "retained request collision")
        state = root / LEDGER
        require(not writer.present(state / "requests" / token), "writer request already attempted")
        require(not writer.present(root / f"{stage}/termination.json")
                and not writer.present(root / f"{stage}/result-catalog.json"),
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

        plan_raw = remember(f"{stage}/plan.json", publication.MAX_PLAN)
        plan = writer.decode(plan_raw)
        require(type(plan) is dict and set(plan) == publication.PLAN_KEYS | {"confirmation_sha256"} | ({"prefix_sha256"} if v2 else set())
                and plan["request_id"] == token and plan["manifest_sha256"] == binding["manifest_sha256"]
                and all(writer.matches(writer.HASH, plan[k])
                        for k in set(plan) - {"request_id", "old_media"})
                and plan_raw == publication.canonical(plan)
                and writer.digest(plan_raw) == expected_plan_sha256, "dispatch plan mismatch")
        if v2:
            require(plan["prefix_sha256"] == expected_prefix_sha256, "plan prefix binding")
        manifest_raw = remember(f"{stage}/manifest.json", writer.MAX_MANIFEST)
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
                and remember(f"{admin_dir}/{token}/prepared.png", writer.MAX_FILE) == prepared,
                "prepared identity mismatch")
        old_raw = remember(f"{stage}/old-catalog.json", writer.MAX_CATALOG)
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
        if v2:
            require(retained.names(root / stage, len(retained.INPUTS)) == set(retained.INPUTS)
                    and retained.names(root / admin_dir / token, 2) == {"request.json", "prepared.png"},
                    "current stage inventory mismatch")
            require(retained.verify_prefix(root, store, history, token, expected_writer_sha256, production=production) == expected_prefix_sha256,
                    "retained prefix mismatch")
            writer.verify_current_tips(publication.parse_catalog(old_raw), history, require_all=True, root=root)
        else:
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
            if v2:
                require(remember(f"{stage}/{name}.json", writer.MAX_MANIFEST) == raw,
                        "registry snapshot mismatch")
        admin_raw = remember(f"{admin_dir}/{token}/request.json", writer.MAX_MANIFEST)
        record = {k: manifest[k] for k in ("request_id", "activity_id", "page_index", "catalog_sha256")}
        record.update(state="DISPATCHING", old_preview=entry["pages"][index - 1]["preview"],
                      manifest=manifest)
        require(writer.decode(admin_raw) == record, "ADMIN confirmation mismatch")
        confirmation = {"schema": confirmation_schema, "binding": binding,
                        "record": record, "slots": slots,
                        "history_sha256": writer.digest(publication.canonical([])),
                        "writer_source_sha256": expected_writer_sha256}
        if v2:
            confirmation["history_sha256"] = retained.history_identity(history)
            confirmation["prefix_sha256"] = expected_prefix_sha256
        confirmation_raw = remember(f"{stage}/confirmation.json", publication.MAX_PLAN)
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
            (f"{stage}/prior.xml", "prior_sitemap_sha256", publication.MAX_BYTES),
            (f"{stage}/candidate.xml", "candidate_sitemap_sha256", publication.MAX_BYTES),
            (f"{stage}/generator.py", "generator_sha256", 100_000),
        ):
            raw = remember(relative, limit, private=relative == f"{stage}/prior.xml")
            require(writer.digest(raw) == plan[key], "publication input binding mismatch")
            if relative == f"{stage}/prior.xml":
                require(remember("public/sitemap.xml", limit, private=False) == raw,
                        "prior sitemap mismatch")

        def check(*, result_absent=True):
            # Prior history is immutable throughout this request. Exclude only
            # this request's prospective job, not any unrelated evidence.
            if v2:
                expected_files = set(retained.INPUTS)
                if writer.present(root / start):
                    expected_files.add("worker-start.json")
                if not result_absent:
                    expected_files.add("worker-result.json")
                require(retained.names(root / stage, len(expected_files)) == expected_files
                        and retained.names(root / admin_dir / token, 2) == {"request.json", "prepared.png"},
                        "current stage inventory drift")
                require(retained.verify_prefix(root, store, history, token, expected_writer_sha256, production=production) == expected_prefix_sha256,
                        "retained prefix drift")
            store.check()
            require(store.history() == records and source_identity(v2=v2, production=production) == expected_writer_sha256,
                    "reservation or source drift")
            require(not writer.present(store.root / token), "retained request collision")
            require(not result_absent or not writer.present(root / result_path), "result already exists")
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
        start_record = {"binding": binding, "plan_sha256": expected_plan_sha256}
        if v2:
            start_record["prefix_sha256"] = expected_prefix_sha256
        start_raw = publication.canonical(start_record)
        publication.write_once(root / start, start_raw)
        require(remember(start, publication.MAX_PLAN) == start_raw, "worker start drift")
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
        publication.write_once(root / result_path, result_raw)
        check(result_absent=False)
        require(publication.read_fixed(root, result_path, writer.MAX_MANIFEST) == result_raw,
                "worker result drift")
        return result
