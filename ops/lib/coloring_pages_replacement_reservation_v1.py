"""Isolated source model for the publication reservation; never a runtime adapter."""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import stat
from pathlib import Path


ROOT_NAME = '.page-replacement-reservations'
PHASES = ('RESERVED', 'DISPATCH_INTENT', 'LOCAL_VERIFIED', 'SITEMAP_READY',
          'PUBLIC_VERIFIED', 'RELEASED')
MAX_RECORD = 4096
BINDING = {'request_id', 'manifest_sha256', 'catalog_sha256', 'activity_id',
           'page_index', 'prepared_sha256', 'prepared_bytes', 'executor_digest', 'inventory_sha256'}

# Legacy release pins stay immutable; these paths must be proven unavailable.
PARTICIPANTS = {
    'admin': 'GUARDED',
    'classification': 'GUARDED',
    'category-topic-projection': 'GUARDED',
    'taxonomy-expansion': 'GUARDED',
    'bulk-links': 'GUARDED',
    'drive-ingest-pinned': 'EXCLUDED',
    'sitemap-publish-pinned': 'EXCLUDED',
    'sitemap-writer-gate-pinned': 'EXCLUDED',
    'catalog-hide-pinned': 'EXCLUDED',
    'catalog-hide-alphabet-pinned': 'EXCLUDED',
    'catalog-hide-alphabet-stale-sitemap-pinned': 'EXCLUDED',
    'direct-importer-and-other-writers': 'EXCLUDED',
    'backup-and-restore': 'EXCLUDED',
}


class Block(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise Block(message)


def hex_value(value, length):
    return type(value) is str and len(value) == length and all(c in '0123456789abcdef' for c in value)


def validate_binding(value):
    require(type(value) is dict and set(value) == BINDING, 'binding schema')
    require(hex_value(value['request_id'], 32), 'request identity')
    require(all(hex_value(value[k], 64) for k in ('manifest_sha256', 'catalog_sha256', 'prepared_sha256', 'inventory_sha256')), 'digest identity')
    require(type(value['activity_id']) is str and re.fullmatch(r'[0-9]{7}', value['activity_id']) is not None, 'activity identity')
    require(type(value['page_index']) is int and 1 <= value['page_index'] <= 12, 'page index')
    require(type(value['prepared_bytes']) is int and 1 <= value['prepared_bytes'] <= 50 * 1024 * 1024, 'prepared size')
    digest = value['executor_digest']
    require(type(digest) is str and digest.startswith('sha256:') and hex_value(digest[7:], 64), 'executor identity')


def encode(value):
    raw = (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')
    require(len(raw) <= MAX_RECORD, 'record bound')
    return raw


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate record key')
        result[key] = value
    return result


def decode(raw):
    try:
        result = json.loads(raw, object_pairs_hook=unique_pairs)
    except (ValueError, RecursionError) as exc:
        raise Block('record invalid') from exc
    require(encode(result) == raw, 'record not canonical')
    return result


def digest_record(record):
    return hashlib.sha256(encode(record)).hexdigest()


def validate_inventory(inventory, expected_sha256):
    """Fixture admission only; digests do not prove installed runtime exclusion."""
    require(type(inventory) is dict and set(inventory) == set(PARTICIPANTS), 'participant inventory incomplete')
    for name, required_status in PARTICIPANTS.items():
        entry = inventory[name]
        require(type(entry) is dict and set(entry) == {'status', 'evidence_sha256'}
                and entry['status'] == required_status
                and hex_value(entry['evidence_sha256'], 64), 'participant not proven safe')
    require(digest_record(inventory) == expected_sha256, 'participant inventory drift')


def validate_record(record, binding, index, history):
    require(type(record) is dict and set(record) == {'schema', 'binding', 'phase', 'previous_sha256', 'evidence'}, 'record schema')
    validate_binding(record['binding'])
    require(record['binding'] == binding and record['schema'] == 'page-replacement-reservation-v1'
            and record['phase'] == PHASES[index], 'transition binding')
    require(record['previous_sha256'] == (digest_record(history[-1]) if history else None), 'transition chain')
    evidence = record['evidence']
    keys = (
        set(),
        {'dispatch_sha256'},
        {'outcome', 'catalog_sha256', 'writer_receipt_sha256', 'termination_sha256'},
        {'catalog_sha256', 'prior_sitemap_sha256', 'candidate_sitemap_sha256', 'generator_sha256', 'sitemap_executor_sha256'},
        {'catalog_sha256', 'sitemap_sha256', 'public_evidence_sha256'},
        {'terminal_evidence_sha256'},
    )[index]
    require(type(evidence) is dict and set(evidence) == keys, 'phase evidence schema')
    require(all(hex_value(evidence[k], 64) for k in keys - {'outcome'}), 'phase evidence digest')
    if index == 2:
        require(evidence['outcome'] in ('COMMITTED', 'NO_CHANGE'), 'writer outcome')
        require((evidence['catalog_sha256'] == binding['catalog_sha256']) == (evidence['outcome'] == 'NO_CHANGE'), 'writer catalog identity')
    if index in (3, 4):
        require(evidence['catalog_sha256'] == history[2]['evidence']['catalog_sha256'], 'catalog identity drift')
    if index == 4:
        require(evidence['sitemap_sha256'] == history[3]['evidence']['candidate_sitemap_sha256'], 'sitemap identity drift')


def missing(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def identity(path, uid, gid, mode, directory=False):
    info = path.lstat()
    require((stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            and (info.st_uid, info.st_gid) == (uid, gid)
            and stat.S_IMODE(info.st_mode) == mode, 'unsafe reservation identity')
    return info


def inode(info):
    return info.st_dev, info.st_ino


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def guard_ordinary_writer(path, fd, uid, gid):
    """Embedded in standalone writers; call on their held publication lock."""
    path = Path(path).absolute()
    parent = path.parent
    before = parent.lstat()
    if (parent.resolve(strict=True) != parent or not stat.S_ISDIR(before.st_mode)
            or (before.st_uid, before.st_gid) != (uid, gid)
            or stat.S_IMODE(before.st_mode) & 0o022):
        raise RuntimeError('unsafe publication lock directory')
    held = os.fstat(fd)

    def verify_lock():
        current = path.lstat()
        ancestor = parent.lstat()
        if (parent.resolve(strict=True) != parent
                or (ancestor.st_dev, ancestor.st_ino, ancestor.st_mode, ancestor.st_uid, ancestor.st_gid)
                != (before.st_dev, before.st_ino, before.st_mode, before.st_uid, before.st_gid)
                or (current.st_dev, current.st_ino) != (held.st_dev, held.st_ino)
                or not stat.S_ISREG(current.st_mode) or current.st_nlink != 1
                or stat.S_IMODE(current.st_mode) != 0o600
                or (current.st_uid, current.st_gid) != (uid, gid)):
            raise RuntimeError('unsafe publication lock identity')

    verify_lock()
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    root = parent / '.page-replacement-reservations'
    try:
        info = root.lstat()
    except FileNotFoundError:
        info = None
    if info is not None:
        if (not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700
                or (info.st_uid, info.st_gid) != (uid, gid)):
            raise RuntimeError('unsafe replacement reservation storage')
        try:
            (root / 'active').lstat()
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError('replacement reservation active')
        again = root.lstat()
        if (again.st_dev, again.st_ino, again.st_mode, again.st_uid, again.st_gid) != (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid):
            raise RuntimeError('replacement reservation storage changed')
    verify_lock()


class LockedStore:
    def __init__(self, path, uid, gid, fd):
        self.path, self.uid, self.gid, self.fd = path, uid, gid, fd
        self.root = path.parent / ROOT_NAME
        self.active = self.root / 'active'
        self.parent_info = path.parent.lstat()
        self.root_inode = None if missing(self.root) else inode(identity(self.root, uid, gid, 0o700, True))
        self.active_inode = None if missing(self.active) else inode(identity(self.active, uid, gid, 0o700, True))

    def check(self):
        require(self.fd is not None, 'lock scope ended')
        parent = self.path.parent.lstat()
        require(self.path.parent.resolve(strict=True) == self.path.parent and inode(parent) == inode(self.parent_info)
                and (parent.st_mode, parent.st_uid, parent.st_gid) == (self.parent_info.st_mode, self.parent_info.st_uid, self.parent_info.st_gid), 'lock ancestor changed')
        require(inode(identity(self.path, self.uid, self.gid, 0o600)) == inode(os.fstat(self.fd)), 'lock inode changed')
        root_inode = None if missing(self.root) else inode(identity(self.root, self.uid, self.gid, 0o700, True))
        require(root_inode == self.root_inode, 'reservation storage changed')
        active_inode = None if missing(self.active) else inode(identity(self.active, self.uid, self.gid, 0o700, True))
        require(active_inode == self.active_inode, 'active reservation changed')

    def ordinary_guard(self):
        self.check()
        try:
            guard_ordinary_writer(self.path, self.fd, self.uid, self.gid)
        except RuntimeError as exc:
            raise Block(str(exc)) from exc

    def read(self, path):
        before = identity(path, self.uid, self.gid, 0o600)
        require(before.st_size <= MAX_RECORD, 'record bound')
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, 'rb') as handle:
            require(inode(before) == inode(os.fstat(handle.fileno())), 'record inode changed')
            raw = handle.read(MAX_RECORD + 1)
        require(len(raw) <= MAX_RECORD and inode(before) == inode(identity(path, self.uid, self.gid, 0o600)), 'record drift')
        return decode(raw)

    def write_new(self, path, data):
        self.check()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(encode(data))
            handle.flush()
            os.fsync(handle.fileno())
        fsync_dir(path.parent)

    def history(self):
        self.check()
        identity(self.active, self.uid, self.gid, 0o700, True)
        current = self.read(self.active / 'current.json')
        require(type(current) is dict and set(current) == {'schema', 'binding', 'phase', 'previous_sha256', 'evidence'}, 'record schema')
        validate_binding(current['binding'])
        require(current['phase'] in PHASES, 'record phase')
        n = PHASES.index(current['phase'])
        expected = {'current.json', 'inventory.json'} | {f'{i}.json' for i in range(n + 1)}
        with os.scandir(self.active) as entries:
            for i, item in enumerate(entries):
                require(i < len(PHASES) + 2 and item.name in expected, 'interrupted transition')
                expected.remove(item.name)
        require(not expected, 'missing transition evidence')
        validate_inventory(self.read(self.active / 'inventory.json'), current['binding']['inventory_sha256'])
        history = []
        for i in range(n + 1):
            record = self.read(self.active / f'{i}.json')
            validate_record(record, current['binding'], i, history)
            history.append(record)
        require(encode(history[-1]) == encode(current), 'pointer mismatch')
        return history

    def load(self):
        return self.history()[-1]

    def reserve(self, binding, inventory):
        validate_binding(binding)
        validate_inventory(inventory, binding['inventory_sha256'])
        self.ordinary_guard()
        if missing(self.root):
            self.root.mkdir(mode=0o700)
            self.root_inode = inode(identity(self.root, self.uid, self.gid, 0o700, True))
            fsync_dir(self.root.parent)
        self.check()
        require(missing(self.root / binding['request_id']), 'request already retained')
        # The directory itself blocks ordinary writers, including incomplete records.
        self.active.mkdir(mode=0o700)
        self.active_inode = inode(identity(self.active, self.uid, self.gid, 0o700, True))
        fsync_dir(self.root)
        current = {'schema': 'page-replacement-reservation-v1', 'binding': binding,
                   'phase': PHASES[0], 'previous_sha256': None, 'evidence': {}}
        self.write_new(self.active / 'inventory.json', inventory)
        self.write_new(self.active / '0.json', current)
        self.write_new(self.active / 'current.json', current)
        return current

    def advance(self, binding, expected, next_phase, evidence):
        require(next_phase != 'RELEASED', 'use verified release')
        return self._advance(binding, expected, next_phase, evidence)

    def _advance(self, binding, expected, next_phase, evidence):
        history = self.history()
        current = history[-1]
        validate_binding(binding)
        require(current['binding'] == binding and current['phase'] == expected, 'stale reservation')
        require(expected in PHASES[:-1] and PHASES[PHASES.index(expected) + 1] == next_phase, 'invalid transition')
        candidate = dict(current, phase=next_phase, previous_sha256=digest_record(current), evidence=evidence)
        validate_record(candidate, binding, PHASES.index(next_phase), history)
        self.write_new(self.active / f'{PHASES.index(next_phase)}.json', candidate)
        self.write_new(self.active / 'current.next', candidate)
        self.check()
        os.replace(self.active / 'current.next', self.active / 'current.json')
        fsync_dir(self.active)
        return candidate

    def release(self, binding, evidence):
        # Fixture only: caller must supply independently verified terminal evidence.
        self._advance(binding, 'PUBLIC_VERIFIED', 'RELEASED', evidence)
        self.check()
        target = self.root / binding['request_id']
        require(missing(target), 'retained request collision')
        os.rename(self.active, target)
        fsync_dir(self.root)
        self.active_inode = None


@contextlib.contextmanager
def locked_store(lock, uid, gid):
    path = Path(lock).absolute()
    require(path.name == '.lock' and path.resolve(strict=True) == path, 'unsafe lock path')
    require(not path.is_relative_to(Path('/srv/coloring-pages-content')), 'production reservation disabled')
    parent = path.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and (parent.st_uid, parent.st_gid) == (uid, gid) and not stat.S_IMODE(parent.st_mode) & 0o022, 'unsafe lock directory')
    before = identity(path, uid, gid, 0o600)
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    store = None
    try:
        require(inode(before) == inode(os.fstat(fd)), 'lock inode changed')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        store = LockedStore(path, uid, gid, fd)
        store.check()
        yield store
    finally:
        if store is not None:
            store.fd = None
        os.close(fd)
