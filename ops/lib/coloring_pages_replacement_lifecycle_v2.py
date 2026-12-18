"""Explicit v2 lifecycle fixture; no installed adapter or migration."""
from coloring_pages_replacement_lifecycle_v1 import (
    ARCH, CAT, LEDGER, RES, LOCK, SCHEMA, MAX_FILE, scan, parse_entries, data,
    validate_reservations, backup_serialization, exclusive_write, digest,
    fixture_root_for_lock, slot_paths, locked_store, fsync_dir, require, writer,
)
from coloring_pages_replacement_retained_v2 import archive_paths, verify_retained
import os
import coloring_pages_sitemap_candidate_v1 as sitemap
import coloring_pages_replacement_publication_v1 as pub
import re
from pathlib import Path

def preserved_digest(files, ident, history):
    prefixes = [f'public/media/{ident}/', f'originals/{ident}/', f'{LEDGER}/{ident}/']
    exact = {f'inbox/{ident}.png'} | {f'inbox/{ident}-{i}.png' for i in range(1, 13)}
    for (activity, index, _), (record, _, _) in history.items():
        if activity == ident:
            request = record['request_id']
            prefixes.append(f'{LEDGER}/requests/{request}/')
            exact |= {f'{LEDGER}/staged/{request}.json', f'inbox/replacement-{request}-{ident}-{index}.png'}
    exact |= archive_paths(files, ident)
    bound = {path: {'mode': mode, 'sha256': digest(raw), 'size_bytes': len(raw)}
             for path, (mode, raw) in files.items() if path in exact or path.startswith(tuple(prefixes))}
    return digest(writer.encoded(dict(sorted(bound.items()))))


def validate(root, files, dirs, expected_prefix):
    """Exact fixture schema, not a proof of compatibility with installed operators."""
    mandatory = {'.', 'public', 'public/media', 'originals', 'inbox', 'state', 'state/drive-ingest',
                 'state/admin-publish', 'state/backup', ARCH, LEDGER, LEDGER + '/requests', LEDGER + '/staged', 'staging', 'state/admin-publish/page-replacements'}
    require(mandatory <= set(dirs), 'required inventory directory missing')
    entries, live = parse_entries(data(files, CAT))
    sitemap.validate_xml(data(files,'public/sitemap.xml'), sitemap.expected_previews(entries))
    all_entries = dict(live)
    archives = {}
    expected = {CAT} | validate_reservations(files, dirs)
    expected |= set(files) & {'public/categories.json', 'public/topics.json', 'public/sitemap.xml'}
    for path in files:
        if not path.startswith(ARCH + '/'):
            continue
        record = writer.decode(data(files, path))
        ident = Path(path).stem
        require(path == f'{ARCH}/{ident}.json' and re.fullmatch(r'[0-9]{7}', ident) is not None
                and files[path][0] == 0o600 and type(record) is dict
                and record.get('schema') == SCHEMA and record.get('id') == ident
                and record.get('state') in ('archived', 'restored')
                and type(record.get('entry')) is dict and record['entry'].get('id') == ident,
                'invalid or interrupted archive record')
        keys = {'schema', 'id', 'state', 'archived_at', 'catalog_before_sha256', 'entry',
                'catalog_after_sha256', 'fixture_preserved_sha256'}
        if record['state'] == 'restored':
            keys |= {'restore_catalog_before_sha256', 'restore_catalog_after_sha256'}
        require(set(record) == keys and type(record['archived_at']) is int and record['archived_at'] >= 0
                and all(writer.matches(writer.HASH, record[k]) for k in keys if k.endswith('_sha256')),
                'invalid archive evidence')
        require((ident not in live) if record['state'] == 'archived' else live.get(ident) == record['entry'],
                'archive/live identity conflict')
        all_entries[ident] = record['entry']
        archives[ident] = record
        expected.add(path)
    state = root / LEDGER
    history = writer.scan_history(root, state, state / 'requests')
    # The pinned writer validates prior receipts, exact old/candidate catalogue delta,
    # immutable bytes and predecessor chains. Reject orphan records/job files too.
    prior = set()
    for key, (record, request, _) in history.items():
        ident, index, print_hash = key
        require(ident in all_entries, 'history without live/archive identity')
        job = f'{LEDGER}/requests/{record["request_id"]}'
        staged = f'{LEDGER}/staged/{record["request_id"]}.json'
        inbox = f'inbox/replacement-{record["request_id"]}-{ident}-{index}.png'
        require(data(files, staged) == data(files, job + '/manifest.json')
                and writer.identity(data(files, inbox)) == request['prepared'], 'staged/inbox identity drift')
        expected |= {staged, inbox, f'{LEDGER}/{ident}/{index}/{print_hash}.json'}
        expected |= {f'{job}/{name}' for name in ('intent.json', 'committed.json', 'manifest.json',
                                                  'catalog.json', 'old_catalog.json')}
        expected |= {f'{job}/{record["source_filename"]}', f'originals/{ident}/{record["source_filename"]}'}
        for url in record['pointers'].values():
            expected |= {'public' + url, f'{job}/{Path(url).name}'}
        for url in record['prior_pointers'].values():
            expected.add('public' + url)
        prior.add(record['prior_pointers']['print'])
    for ident, entry in all_entries.items():
        if 'pages' not in entry:
            require(not any(key[0] == ident for key in history), 'legacy identity has revision history')
            paths = {role: f'/media/{ident}/{role}.{ext}' for role, ext in
                     (('print', 'png'), ('preview', 'webp'), ('thumb', 'webp'))}
            require(all(entry.get(role) == url for role, url in paths.items()), 'legacy media shape')
            require(data(files, f'originals/{ident}/source.png') == data(files, f'inbox/{ident}.png'), 'legacy inbox drift')
            expected |= {'public' + url for url in paths.values()} | {f'originals/{ident}/source.png', f'inbox/{ident}.png'}
            continue
        paths = slot_paths(entry)
        expected |= {'public' + url for url in paths}
        for i, page in enumerate(entry['pages'], 1):
            writer.slot_identity(root, state, ident, i, page, entry['thumb'], history=history)
            stable = f'originals/{ident}/source-{i}.png'
            inbox = f'inbox/{ident}-{i}.png'
            require(data(files, stable) == data(files, inbox), 'original indexed inbox drift')
            expected |= {stable, inbox}
            # Current pointer must be the unique committed tip for its slot.
            tips = [r['pointers']['print'] for (a, n, _), (r, _, _) in history.items()
                    if (a, n) == (ident, i) and r['pointers']['print'] not in prior]
            require(len(tips) <= 1 and page['print'] == (tips[0] if tips else f'/media/{ident}/print-{i}.png'),
                    'current pointer is not unique committed tip')
        require(all(n <= len(entry['pages']) for a, n, _ in history if a == ident), 'history slot outside activity')
    expected |= verify_retained(root, files, dirs, all_entries, history, expected_prefix)
    for ident, record in archives.items():
        require(record['fixture_preserved_sha256'] == preserved_digest(files, ident, history), 'archive preserved bytes drift')
    require(set(files) == expected, 'missing or unknown fixture inventory file')
    expected_dirs = mandatory | ({RES} if RES in dirs else set())
    for path in expected:
        expected_dirs.update(p.as_posix() for p in Path(path).parents)
    require(set(dirs) == expected_dirs, 'missing or unknown fixture directory')
    return entries, archives, history


def checked_snapshot(root, store, expected_prefix):
    store.ordinary_guard()
    before = scan(root)
    result = validate(root, *before, expected_prefix)
    require(scan(root) == before, 'inventory drift during validation')
    store.ordinary_guard()
    return before, result


def backup_snapshot(lock, expected_prefix):
    """Read-only acceptance capture; no backup core/wrapper, encryption or transport."""
    root = fixture_root_for_lock(lock)
    with backup_serialization(root) as check_backup:
        with locked_store(lock, os.geteuid(), os.getegid()) as store:
            snapshot, _ = checked_snapshot(root, store, expected_prefix)
            check_backup()
            return snapshot


def verify_restored(lock, expected, expected_prefix):
    """Independently locked restored fixture must contain exact accepted bytes/modes."""
    require(backup_snapshot(lock, expected_prefix) == expected, 'restore inventory mismatch')
    return True


def lifecycle(lock, action, ident, expected_catalog_sha, expected_prefix):
    """One fixture archive/restore; delete is never implemented or authorized."""
    root = fixture_root_for_lock(lock)
    require(action in ('archive', 'restore') and type(ident) is str
            and re.fullmatch(r'[0-9]{7}', ident) is not None, 'unsupported lifecycle action')
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        before, (entries, archives, history) = checked_snapshot(root, store, expected_prefix)
        files, dirs = before
        require(digest(data(files, CAT)) == expected_catalog_sha, 'stale catalogue')
        if action == 'archive':
            require(ident not in archives, 'archive ID already reserved')
            matches = [e for e in entries if e['id'] == ident]
            require(len(matches) == 1, 'archive target missing')
            record = {'schema': SCHEMA, 'id': ident, 'state': 'prepared', 'archived_at': 0,
                      'catalog_before_sha256': expected_catalog_sha, 'entry': matches[0],
                      'fixture_preserved_sha256': preserved_digest(files, ident, history)}
            candidate = [e for e in entries if e['id'] != ident]
        else:
            require(ident in archives and archives[ident]['state'] == 'archived', 'archive not restorable')
            record = dict(archives[ident], state='restore-prepared', restore_catalog_before_sha256=expected_catalog_sha)
            candidate = entries + [record['entry']]
        archive = f'{ARCH}/{ident}.json'
        intent = writer.encoded(record)
        candidate_raw = writer.encoded(candidate)
        require(len(candidate_raw) <= MAX_FILE, 'candidate catalogue bound')
        require(scan(root) == before, 'inventory drift before intent')
        store.ordinary_guard()
        # A durable intent precedes all catalogue mutation. Any interruption blocks
        # later backup/lifecycle; no replay, cleanup, rollback or alternate commit.
        if action == 'archive':
            exclusive_write(root / archive, intent, 0o600)
        else:
            next_path = root / (archive + '.next')
            exclusive_write(next_path, intent, 0o600)
            store.ordinary_guard()
            os.replace(next_path, root / archive)
            fsync_dir((root / archive).parent)
        after_intent = dict(files, **{archive: (0o600, intent)})
        require(scan(root) == (after_intent, dirs), 'inventory drift after intent')
        temp = root / 'public/.lifecycle-catalog.next'
        exclusive_write(temp, candidate_raw, files[CAT][0])
        require(scan(root) == (dict(after_intent, **{'public/.lifecycle-catalog.next': (files[CAT][0], candidate_raw)}), dirs),
                'inventory drift before catalogue commit')
        store.ordinary_guard()
        os.replace(temp, root / CAT)
        fsync_dir((root / CAT).parent)
        committed = dict(after_intent, **{CAT: (files[CAT][0], candidate_raw)})
        require(scan(root) == (committed, dirs), 'inventory drift after catalogue commit')
        generator=Path(sitemap.__file__).with_name('coloring_pages_sitemap_generator_candidate_v1.py')
        require(sitemap.generator_blob(generator.read_bytes())==pub.CANDIDATE_GENERATOR_BLOB,'generator pin')
        xml=sitemap.invoke_generator(generator,root/CAT,digest(candidate_raw))
        sitemap.validate_xml(xml,sitemap.expected_previews(candidate))
        sitemap_path='public/sitemap.xml'
        sitemap_temp=root/'public/.lifecycle-sitemap.next'
        exclusive_write(sitemap_temp,xml,files[sitemap_path][0])
        require(scan(root)==(dict(committed,**{'public/.lifecycle-sitemap.next':(files[sitemap_path][0],xml)}),dirs),'lifecycle sitemap drift')
        store.ordinary_guard()
        os.replace(sitemap_temp,root/sitemap_path)
        fsync_dir(sitemap_temp.parent)
        committed[sitemap_path]=(files[sitemap_path][0],xml)
        require(scan(root)==(committed,dirs),'lifecycle sitemap commit drift')
        record.update(state='archived' if action == 'archive' else 'restored')
        record['catalog_after_sha256' if action == 'archive' else 'restore_catalog_after_sha256'] = digest(candidate_raw)
        final = writer.encoded(record)
        next_path = root / (archive + '.next')
        exclusive_write(next_path, final, 0o600)
        require(scan(root) == (dict(committed, **{archive + '.next': (0o600, final)}), dirs), 'inventory drift before receipt')
        store.ordinary_guard()
        os.replace(next_path, root / archive)
        fsync_dir((root / archive).parent)
        after, _ = checked_snapshot(root, store, expected_prefix)
        require(after == (dict(committed, **{archive: (0o600, final)}), dirs), 'lifecycle final evidence drift')
        return digest(candidate_raw)
