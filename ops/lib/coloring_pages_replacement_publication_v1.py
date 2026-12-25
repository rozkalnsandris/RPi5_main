"""Synthetic reservation/publication integration; never an installed runtime adapter."""
import contextlib
import copy
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

from coloring_pages_replacement_reservation_v1 import (
    Block, hex_value, locked_store, require, unique_pairs, validate_binding,
    fsync_dir,
)

MAX_BYTES = 50_000_000
MAX_PLAN = 64_000
MAX_MEDIA_TOTAL = 128_000_000
CANDIDATE_GENERATOR_BLOB = '4b90d15dafd654f6fc6ed6271c2919cead84166e'
FIXTURE_PREFIX = 'cp-replacement-fixture-'
PLAN_KEYS = {'request_id', 'manifest_sha256', 'prior_sitemap_sha256',
             'candidate_sitemap_sha256', 'generator_sha256',
             'sitemap_executor_sha256', 'old_media'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                     allow_nan=False).encode('ascii')
    require(len(raw) <= MAX_PLAN, 'fixture evidence bound')
    return raw


def fixture_root_for_lock(lock):
    path = Path(lock).absolute()
    root = path.parents[2]
    require(path == root / 'state/drive-ingest/.lock'
            and root.parent == Path(tempfile.gettempdir()).resolve()
            and root.name.startswith(FIXTURE_PREFIX)
            and root.resolve(strict=True) == root, 'isolated fixture only')
    info = root.lstat()
    require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
            and (info.st_uid, info.st_gid) == (os.geteuid(), os.getegid()), 'unsafe fixture root')
    return root


@contextlib.contextmanager
def ordinary_lock(lock, uid, gid):
    fixture_root_for_lock(lock)
    require((uid, gid) == (os.geteuid(), os.getegid()), 'fixture owner mismatch')
    with locked_store(lock, uid, gid) as store:
        store.ordinary_guard()
        yield
        store.check()


_COMPONENT = re.compile(r'[A-Za-z0-9._-]+')


def _fixed_parts(relative):
    if isinstance(relative, Path):
        parts = relative.parts
    elif isinstance(relative, str):
        parts = tuple(relative.split('/'))
    else:
        parts = ()
    require(parts and not Path(relative).is_absolute(), 'unsafe fixture path')
    for part in parts:
        if part in {'.', '..'} or _COMPONENT.fullmatch(part) is None:
            raise Block('unsafe fixture path component')
    return parts


def read_fixed(root, relative, limit=MAX_BYTES):
    parts = _fixed_parts(relative)
    path = root.joinpath(*parts)
    require(path.is_relative_to(root)
            and path.resolve(strict=True) == path, 'unsafe fixture path')
    for ancestor in path.parents:
        if ancestor == root.parent:
            break
        info = ancestor.lstat()
        require(stat.S_ISDIR(info.st_mode) and not stat.S_IMODE(info.st_mode) & 0o022
                and (info.st_uid, info.st_gid) == (os.geteuid(), os.getegid()), 'unsafe fixture ancestor')
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
            and (before.st_uid, before.st_gid) == (os.geteuid(), os.getegid())
            and not stat.S_IMODE(before.st_mode) & 0o022
            and 0 < before.st_size <= limit, 'unsafe fixture file')
    def fingerprint(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
                info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)
    def open_child(parent_fd, part, directory):
        # Open the canonical existing directory entry, never the raw
        # caller-supplied component string.
        matches = [name for name in os.listdir(parent_fd) if name == part]
        require(len(matches) == 1, 'unsafe fixture path')
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
        if directory:
            flags |= os.O_DIRECTORY
        return os.open(matches[0], flags, dir_fd=parent_fd)

    dir_fds = []
    try:
        dir_fds.append(os.open(root, os.O_RDONLY | os.O_DIRECTORY
                                 | os.O_NOFOLLOW | os.O_CLOEXEC))
        for part in parts[:-1]:
            dir_fds.append(open_child(dir_fds[-1], part, True))
        fd = open_child(dir_fds[-1], parts[-1], False)
    finally:
        for dir_fd in reversed(dir_fds):
            os.close(dir_fd)
    with os.fdopen(fd, 'rb') as handle:
        require(fingerprint(os.fstat(handle.fileno())) == fingerprint(before), 'fixture file drift')
        raw = handle.read(limit + 1)
        require(fingerprint(os.fstat(handle.fileno())) == fingerprint(before), 'fixture read drift')
    require(len(raw) == before.st_size and fingerprint(path.lstat()) == fingerprint(before), 'fixture path drift')
    return raw


def parse_catalog(raw):
    try:
        entries = json.loads(raw, object_pairs_hook=unique_pairs,
                             parse_constant=lambda _: require(False, 'invalid JSON constant'))
    except (ValueError, RecursionError) as exc:
        raise Block('catalogue invalid') from exc
    require(type(entries) is list and 0 < len(entries) <= 50_000, 'catalogue bound')
    ids = set()
    for entry in entries:
        require(type(entry) is dict and type(entry.get('id')) is str and entry['id'] not in ids, 'catalogue ID')
        ids.add(entry['id'])
    return entries


def slot_paths(entry):
    activity = entry['id']
    require(re.fullmatch(r'[0-9]{7}', activity) is not None, 'activity ID')
    pages = entry.get('pages')
    require(type(pages) is list and 2 <= len(pages) <= 12, 'activity page count')
    result = {}
    def add(url, role, index):
        stem = role if role == 'thumb' else f'{role}-{index}'
        suffix = 'png' if role == 'print' else 'webp'
        prefix = f'/media/{activity}/'
        require(type(url) is str and url.startswith(prefix), 'media path')
        match = re.fullmatch(re.escape(stem) + r'(?:-([0-9a-f]{64}))?\.' + suffix, url[len(prefix):])
        require(match is not None and url not in result, 'media slot')
        result[url] = match[1]
        return bool(match[1])
    for index, page in enumerate(pages, 1):
        require(type(page) is dict, 'page shape')
        print_version = add(page.get('print'), 'print', index)
        preview_version = add(page.get('preview'), 'preview', index)
        require(print_version == preview_version, 'mixed slot version')
        if index == 1:
            require(entry.get('print') == page['print'] and entry.get('preview') == page['preview'], 'alias drift')
            require(add(entry.get('thumb'), 'thumb', 1) == print_version, 'thumb version drift')
    return result


def catalog_delta(old_raw, new_raw, binding, local):
    require(sha(old_raw) == binding['catalog_sha256'] and sha(new_raw) == local['catalog_sha256'], 'catalogue digest drift')
    old, new = parse_catalog(old_raw), parse_catalog(new_raw)
    indexes = [i for i, entry in enumerate(old) if entry['id'] == binding['activity_id']]
    require(len(indexes) == 1 and len(old) == len(new), 'target absent or catalogue size drift')
    pos = indexes[0]
    before, after = old[pos], new[pos]
    require(after['id'] == before['id'], 'target identity drift')
    old_paths, new_paths = slot_paths(before), slot_paths(after)
    slot = binding['page_index'] - 1
    require(slot < len(before['pages']) and len(before['pages']) == len(after['pages']), 'page count/index drift')
    require(local['outcome'] in ('COMMITTED', 'NO_CHANGE'), 'local outcome')
    if local['outcome'] == 'NO_CHANGE':
        require(old_raw == new_raw, 'no-change drift')
    else:
        adjusted = copy.deepcopy(old)
        target = adjusted[pos]
        for role in ('preview', 'print'):
            url = after['pages'][slot][role]
            require(new_paths[url] is not None, 'replacement must be immutable')
            target['pages'][slot][role] = url
            if slot == 0:
                target[role] = url
        if slot == 0:
            require(new_paths[after['thumb']] is not None, 'replacement thumb must be immutable')
            target['thumb'] = after['thumb']
        require(adjusted == new and before != after, 'unexpected catalogue change')
    return old_paths, new_paths, after


def fixture_identity(raw):
    return {'sha256': sha(raw), 'bytes': len(raw)}


def verify_inputs(root, store, binding, plan):
    validate_binding(binding)
    history = store.history()
    require(history[-1]['binding'] == binding and len(history) >= 3, 'reservation binding/phase')
    require(type(plan) is dict and set(plan) in (PLAN_KEYS, PLAN_KEYS | {'confirmation_sha256'}) and plan['request_id'] == binding['request_id']
            and plan['manifest_sha256'] == binding['manifest_sha256']
            and all(hex_value(plan[key], 64) for key in set(plan) - {'request_id', 'old_media'}), 'fixture plan schema')
    require(sha(canonical(plan)) == history[1]['evidence']['dispatch_sha256'], 'fixture dispatch plan drift')
    require(sha(read_fixed(root, 'staging/manifest.json', MAX_PLAN)) == binding['manifest_sha256'], 'manifest drift')
    if 'confirmation_sha256' in plan:
        from coloring_pages_replacement_execution_v1 import verify_execution_receipt
        verify_execution_receipt(root, store, binding, plan)
    old_raw = read_fixed(root, 'staging/old-catalog.json')
    new_raw = read_fixed(root, 'public/catalog.json')
    local = history[2]['evidence']
    old_paths, new_paths, entry = catalog_delta(old_raw, new_raw, binding, local)
    require(type(plan['old_media']) is dict and set(plan['old_media']) == set(old_paths), 'old media coverage')
    media = {}
    remaining = MAX_MEDIA_TOTAL
    for url, digest in (old_paths | new_paths).items():
        raw = read_fixed(root, 'public' + url, min(MAX_BYTES, remaining))
        remaining -= len(raw)
        if url in old_paths:
            identity = plan['old_media'][url]
            require(type(identity) is dict and set(identity) == {'sha256', 'bytes'}
                    and type(identity['bytes']) is int and fixture_identity(raw) == identity, 'retained media drift')
        if digest is not None:
            require(sha(raw) == digest, 'immutable media digest drift')
        media[url] = raw
    store.check()
    return history, new_raw, entry, media


def sitemap_evidence(plan, local):
    return {'catalog_sha256': local['catalog_sha256'],
            **{key: plan[key] for key in ('prior_sitemap_sha256', 'candidate_sitemap_sha256',
                                         'generator_sha256', 'sitemap_executor_sha256')}}


def verify_candidate(root, store, binding, plan, candidate_module):
    history, raw, entry, media = verify_inputs(root, store, binding, plan)
    # The candidate module is repository source; this is synthetic proof, not a trusted deployed executor.
    require(candidate_module.__name__ == 'coloring_pages_sitemap_candidate_v1'
            and Path(candidate_module.__file__).resolve() == Path(__file__).resolve().with_name('coloring_pages_sitemap_candidate_v1.py')
            and candidate_module.GENERATOR_GIT_BLOB == CANDIDATE_GENERATOR_BLOB, 'candidate module identity')
    generator = read_fixed(root, 'staging/generator.py', 100_000)
    executor = Path(candidate_module.__file__).read_bytes()
    require(sha(generator) == plan['generator_sha256'] and sha(executor) == plan['sitemap_executor_sha256']
            and candidate_module.generator_blob(generator) == candidate_module.GENERATOR_GIT_BLOB, 'candidate source pin drift')
    xml = read_fixed(root, 'staging/candidate.xml')
    require(sha(xml) == plan['candidate_sitemap_sha256'], 'candidate sitemap drift')
    generated = candidate_module.invoke_generator(root / 'staging/generator.py', root / 'public/catalog.json', sha(raw))
    require(generated == xml and read_fixed(root, 'staging/generator.py', 100_000) == generator
            and read_fixed(root, 'public/catalog.json') == raw, 'candidate generation mismatch')
    candidate_module.validate_xml(xml, candidate_module.expected_previews(parse_catalog(raw)))
    store.check()
    return history, raw, entry, media, xml


def write_once(path, raw, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
    with os.fdopen(fd, 'wb') as handle:
        os.fchmod(handle.fileno(), mode)
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    fsync_dir(path.parent)


def sitemap_intent(binding, plan):
    return canonical({'request_id': binding['request_id'], 'plan_sha256': sha(canonical(plan)),
                      'candidate_sitemap_sha256': plan['candidate_sitemap_sha256']})


def sitemap_receipt(binding, plan):
    return canonical({'intent_sha256': sha(sitemap_intent(binding, plan)),
                      'published_sha256': plan['candidate_sitemap_sha256']})


def prepare_sitemap(lock, binding, plan, candidate_module):
    root = fixture_root_for_lock(lock)
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        current = store.load()
        require(current['binding'] == binding and current['phase'] == 'LOCAL_VERIFIED', 'sitemap prepare phase')
        history, _, _, _, _ = verify_candidate(root, store, binding, plan, candidate_module)
        require(sha(read_fixed(root, 'public/sitemap.xml')) == plan['prior_sitemap_sha256'], 'prior sitemap drift')
        store.advance(binding, 'LOCAL_VERIFIED', 'SITEMAP_READY', sitemap_evidence(plan, history[2]['evidence']))


def apply_sitemap(lock, binding, plan, candidate_module):
    root = fixture_root_for_lock(lock)
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        history = store.history()
        require(history[-1]['binding'] == binding and history[-1]['phase'] == 'SITEMAP_READY'
                and sha(canonical(plan)) == history[1]['evidence']['dispatch_sha256']
                and history[-1]['evidence'] == sitemap_evidence(plan, history[2]['evidence']), 'sitemap apply phase')
        intent_path = root / 'staging/sitemap-apply-intent.json'
        receipt_path = root / 'staging/sitemap-apply-receipt.json'
        require(not os.path.lexists(intent_path) and not os.path.lexists(receipt_path), 'sitemap apply already attempted')
        require(intent_path.parent.resolve(strict=True) == intent_path.parent, 'unsafe intent directory')
        store.check()
        write_once(intent_path, sitemap_intent(binding, plan))
        history, _, _, _, xml = verify_candidate(root, store, binding, plan, candidate_module)
        prior = read_fixed(root, 'public/sitemap.xml')
        require(sha(prior) == plan['prior_sitemap_sha256'], 'prior sitemap drift')
        if prior != xml:
            stage = root / 'public/.replacement-sitemap.partial'
            write_once(stage, xml, 0o644)
            again, _, _, _, rechecked = verify_candidate(root, store, binding, plan, candidate_module)
            require(again == history and rechecked == xml and read_fixed(root, 'public/sitemap.xml') == prior
                    and read_fixed(root, 'public/.replacement-sitemap.partial') == xml, 'sitemap commit drift')
            store.check()
            os.replace(stage, root / 'public/sitemap.xml')
            fsync_dir(stage.parent)
        require(read_fixed(root, 'public/sitemap.xml') == xml
                and read_fixed(root, 'staging/sitemap-apply-intent.json', MAX_PLAN) == sitemap_intent(binding, plan), 'fixture sitemap commit mismatch')
        store.check()
        write_once(receipt_path, sitemap_receipt(binding, plan))


def verify_public(root, store, binding, plan, candidate_module, capture):
    history, raw, entry, media, xml = verify_candidate(root, store, binding, plan, candidate_module)
    require(history[-1]['phase'] in ('SITEMAP_READY', 'PUBLIC_VERIFIED')
            and history[3]['evidence'] == sitemap_evidence(plan, history[2]['evidence']), 'public verification phase')
    require(read_fixed(root, 'public/sitemap.xml') == xml
            and read_fixed(root, 'staging/sitemap-apply-intent.json', MAX_PLAN) == sitemap_intent(binding, plan)
            and read_fixed(root, 'staging/sitemap-apply-receipt.json', MAX_PLAN) == sitemap_receipt(binding, plan), 'sitemap apply evidence incomplete')
    require(type(capture) is dict and set(capture) == {'request_id', 'catalog_sha256', 'sitemap_sha256', 'responses', 'orders'}
            and capture['request_id'] == binding['request_id'] and capture['catalog_sha256'] == sha(raw)
            and capture['sitemap_sha256'] == sha(xml), 'stale synthetic HTTP capture')
    expected = {'/catalog.json': raw, '/sitemap.xml': xml, **media}
    responses = capture['responses']
    require(type(responses) is dict and set(responses) == set(expected), 'HTTP coverage incomplete')
    for url, data in expected.items():
        response = responses[url]
        require(type(response) is dict and set(response) == {'status', 'body'} and type(response['status']) is int
                and response['status'] == 200 and type(response['body']) is bytes and response['body'] == data, 'HTTP response mismatch')
    orders = {'detail': [page['preview'] for page in entry['pages']],
              'print': [page['print'] for page in entry['pages']],
              'zip': [page['print'] for page in entry['pages']]}
    require(capture['orders'] == orders, 'synthetic consumer order drift')
    evidence = {'request_id': binding['request_id'], 'catalog_sha256': sha(raw), 'sitemap_sha256': sha(xml),
                'responses': {url: fixture_identity(data) for url, data in expected.items()}, 'orders': orders}
    store.check()
    return {'catalog_sha256': sha(raw), 'sitemap_sha256': sha(xml), 'public_evidence_sha256': sha(canonical(evidence))}


def record_public(lock, binding, plan, candidate_module, capture):
    root = fixture_root_for_lock(lock)
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        evidence = verify_public(root, store, binding, plan, candidate_module, capture)
        store.advance(binding, 'SITEMAP_READY', 'PUBLIC_VERIFIED', evidence)


def release_verified(lock, binding, plan, candidate_module, capture):
    root = fixture_root_for_lock(lock)
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        evidence = verify_public(root, store, binding, plan, candidate_module, capture)
        record = store.load()
        require(record['phase'] == 'PUBLIC_VERIFIED' and record['evidence'] == evidence, 'terminal evidence drift')
        store.release(binding, {'terminal_evidence_sha256': sha(canonical(evidence))})
