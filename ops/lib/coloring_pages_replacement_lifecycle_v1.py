"""Isolated lifecycle and backup acceptance model; no runtime adapter or delete."""
import contextlib
import fcntl
import hashlib
import os
import re
import stat
from pathlib import Path

from coloring_pages_replacement_publication_v1 import fixture_root_for_lock, read_fixed, slot_paths
from coloring_pages_replacement_reservation_v1 import (
    Block, PHASES, decode as reservation_decode, fsync_dir, locked_store,
    require, validate_binding, validate_inventory, validate_record,
)
import coloring_pages_replacement_history_candidate_v1 as writer
from coloring_pages_replacement_retained_v1 import archive_paths, verify_retained

CAT = 'public/catalog.json'
ARCH = 'state/admin-publish/archive'
LEDGER = 'state/activity-page-replacement'
RES = 'state/drive-ingest/.page-replacement-reservations'
LOCK = 'state/drive-ingest/.lock'
BACKUP_LOCK = 'state/backup/.lock'
MAINTENANCE_LOCK = 'state/backup/.maintenance-lock'
LOCKS = frozenset({LOCK, BACKUP_LOCK, MAINTENANCE_LOCK})
SCHEMA = 'rozkalns.rpi5-main.coloring-pages-admin-archive.v1'
MAX_FILES = 4096
MAX_TOTAL = 512 * 1024 * 1024
MAX_FILE = 32 * 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def scan(root):
    """Complete bounded fixture inventory, including empty directories and raw bytes."""
    files, dirs = {}, {}
    locks = set()
    count, total = 0, 0
    def visit(path):
        nonlocal count, total
        require(len(path.relative_to(root).parts) <= 8, 'inventory depth bound')
        relative = path.relative_to(root).as_posix()
        require(path.resolve(strict=True) == path, 'unsafe inventory path')
        before = path.lstat()
        mode = stat.S_IMODE(before.st_mode)
        require((before.st_uid, before.st_gid) == (os.geteuid(), os.getegid())
                and not mode & 0o022, 'unsafe inventory owner/mode')
        count += 1
        require(count <= MAX_FILES, 'inventory entry bound')
        if stat.S_ISDIR(before.st_mode):
            dirs[relative] = mode
            with os.scandir(path) as entries:
                for item in entries:
                    require(re.fullmatch(r'[A-Za-z0-9._-]{1,160}', item.name) is not None,
                            'unsafe inventory name')
                    visit(path / item.name)
        else:
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, 'unsafe inventory file')
            if relative in LOCKS:
                require(mode == 0o600 and before.st_size == 0, 'fixture lock file identity')
                locks.add(relative)
            else:
                raw = read_fixed(root, relative, min(MAX_FILE, MAX_TOTAL - total))
                total += len(raw)
                files[relative] = (mode, raw)
        after = path.lstat()
        require((before.st_dev, before.st_ino, before.st_mode, before.st_mtime_ns, before.st_ctime_ns)
                == (after.st_dev, after.st_ino, after.st_mode, after.st_mtime_ns, after.st_ctime_ns),
                'inventory changed while reading')
    visit(root)
    require(locks == LOCKS, 'required fixture lock missing')
    return files, dirs


def parse_entries(raw):
    entries = writer.decode(raw)
    require(type(entries) is list and len(entries) <= MAX_FILES, 'catalogue shape')
    result = {}
    for entry in entries:
        require(type(entry) is dict and type(entry.get('id')) is str
                and re.fullmatch(r'[0-9]{7}', entry['id']) is not None
                and entry['id'] not in result, 'catalogue identity')
        result[entry['id']] = entry
    return entries, result


def data(files, path):
    require(path in files, 'required inventory file missing')
    return files[path][1]


def validate_reservations(files, dirs):
    expected = set()
    if RES in dirs:
        require(dirs[RES] == 0o700, 'reservation root mode')
        retained = [p for p in dirs if str(Path(p).parent) == RES]
        require(len(retained) <= writer.MAX_HISTORY_JOBS, 'retained reservation bound')
        for path in retained:
            request = Path(path).name
            require(re.fullmatch(r'[0-9a-f]{32}', request) is not None and dirs[path] == 0o700,
                    'unresolved reservation directory')
            names = {'inventory.json', 'current.json'} | {f'{i}.json' for i in range(len(PHASES))}
            paths = {f'{path}/{name}' for name in names}
            require(all(p in files and files[p][0] == 0o600 for p in paths), 'reservation file mode')
            records = [reservation_decode(data(files, f'{path}/{i}.json')) for i in range(len(PHASES))]
            require(type(records[0]) is dict and 'binding' in records[0], 'retained binding missing')
            binding = records[0]['binding']
            validate_binding(binding)
            require(binding['request_id'] == request, 'retained request identity')
            validate_inventory(reservation_decode(data(files, f'{path}/inventory.json')), binding['inventory_sha256'])
            for i, record in enumerate(records):
                validate_record(record, binding, i, records[:i])
            require(data(files, f'{path}/current.json') == data(files, f'{path}/{len(PHASES)-1}.json'),
                    'retained pointer drift')
            expected |= paths
    require({p for p in files if p.startswith(RES + '/')} == expected, 'unknown reservation evidence')
    require(all(p == RES or str(Path(p).parent) == RES for p in dirs if p.startswith(RES + '/')),
            'unknown reservation directory')
    return expected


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


def validate(root, files, dirs):
    """Exact fixture schema, not a proof of compatibility with installed operators."""
    mandatory = {'.', 'public', 'public/media', 'originals', 'inbox', 'state', 'state/drive-ingest',
                 'state/admin-publish', 'state/backup', ARCH, LEDGER, LEDGER + '/requests', LEDGER + '/staged'}
    require(mandatory <= set(dirs), 'required inventory directory missing')
    entries, live = parse_entries(data(files, CAT))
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
    expected |= verify_retained(root, files, dirs, all_entries, history)
    for ident, record in archives.items():
        require(record['fixture_preserved_sha256'] == preserved_digest(files, ident, history), 'archive preserved bytes drift')
    require(set(files) == expected, 'missing or unknown fixture inventory file')
    expected_dirs = mandatory | ({RES} if RES in dirs else set())
    for path in expected:
        expected_dirs.update(p.as_posix() for p in Path(path).parents)
    require(set(dirs) == expected_dirs, 'missing or unknown fixture directory')
    return entries, archives, history


def checked_snapshot(root, store):
    store.ordinary_guard()
    before = scan(root)
    result = validate(root, *before)
    require(scan(root) == before, 'inventory drift during validation')
    store.ordinary_guard()
    return before, result


@contextlib.contextmanager
def fixture_serialization(root, relative):
    """Existing empty private lock inode; never create or replace it."""
    require(relative in (MAINTENANCE_LOCK, BACKUP_LOCK), 'fixture serialization role')
    path = root / relative
    require(path.resolve(strict=True) == path, 'unsafe backup serialization path')
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size == 0
            and stat.S_IMODE(before.st_mode) == 0o600
            and (before.st_uid, before.st_gid) == (os.geteuid(), os.getegid()), 'unsafe backup serialization lock')
    def identity(info):
        return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink
    parents = {p: identity(p.lstat()) for p in (root, path.parent.parent, path.parent)}
    require(all(stat.S_ISDIR(p.lstat().st_mode) and not stat.S_IMODE(p.lstat().st_mode) & 0o022
                and (p.lstat().st_uid, p.lstat().st_gid) == (os.geteuid(), os.getegid()) for p in parents),
            'unsafe backup serialization ancestors')
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    def check():
        require(path.resolve(strict=True) == path and identity(path.lstat()) == identity(before)
                and identity(os.fstat(fd)) == identity(before) and os.fstat(fd).st_size == 0
                and all(identity(p.lstat()) == expected for p, expected in parents.items()), 'backup serialization inode drift')
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check()
        yield check
        check()
    finally:
        os.close(fd)


@contextlib.contextmanager
def backup_serialization(root):
    """Model the host wrapper -> backup core -> publication order in a fixture."""
    require(fixture_root_for_lock(root / LOCK) == root, 'fixture serialization root')
    with fixture_serialization(root, MAINTENANCE_LOCK) as maintenance:
        with fixture_serialization(root, BACKUP_LOCK) as backup:
            def check():
                maintenance()
                backup()
            check()
            yield check
            check()


def backup_snapshot(lock):
    """Read-only acceptance capture; no backup core/wrapper, encryption or transport."""
    root = fixture_root_for_lock(lock)
    with backup_serialization(root) as check_backup:
        with locked_store(lock, os.geteuid(), os.getegid()) as store:
            snapshot, _ = checked_snapshot(root, store)
            check_backup()
            return snapshot


def verify_restored(lock, expected):
    """Independently locked restored fixture must contain exact accepted bytes/modes."""
    require(backup_snapshot(lock) == expected, 'restore inventory mismatch')
    return True


def exclusive_write(path, raw, mode):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, 'wb') as stream:
        os.fchmod(stream.fileno(), mode)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    fsync_dir(path.parent)


def lifecycle(lock, action, ident, expected_catalog_sha):
    """One fixture archive/restore; delete is never implemented or authorized."""
    root = fixture_root_for_lock(lock)
    require(action in ('archive', 'restore') and type(ident) is str
            and re.fullmatch(r'[0-9]{7}', ident) is not None, 'unsupported lifecycle action')
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        before, (entries, archives, history) = checked_snapshot(root, store)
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
        record.update(state='archived' if action == 'archive' else 'restored')
        record['catalog_after_sha256' if action == 'archive' else 'restore_catalog_after_sha256'] = digest(candidate_raw)
        final = writer.encoded(record)
        next_path = root / (archive + '.next')
        exclusive_write(next_path, final, 0o600)
        require(scan(root) == (dict(committed, **{archive + '.next': (0o600, final)}), dirs), 'inventory drift before receipt')
        store.ordinary_guard()
        os.replace(next_path, root / archive)
        fsync_dir((root / archive).parent)
        after, _ = checked_snapshot(root, store)
        require(after == (dict(committed, **{archive: (0o600, final)}), dirs), 'lifecycle final evidence drift')
        return digest(candidate_raw)
