"""One-shot coordination of synthetic writer protocol evidence, never runtime dispatch."""
import multiprocessing
import os
import stat
from pathlib import Path

import coloring_pages_replacement_history_candidate_v1 as writer
import coloring_pages_replacement_publication_v1 as pub
import coloring_pages_replacement_reservation_v1 as reservation
from coloring_pages_replacement_reservation_v1 import (
    PARTICIPANTS, ROOT_NAME, digest_record, locked_store, require, missing, fsync_dir,
)

REPO = Path(__file__).resolve().parents[2]
LEDGER = 'state/activity-page-replacement'
RESERVATION = 'state/drive-ingest/' + ROOT_NAME
ADMIN = 'state/admin-publish/page-replacements'
WRITER_SOURCE = '45ece995891c9a995262902d8ad95c22a4a12f8ba4e0ba2141114d6c0ce95e05'
EXCLUDED = frozenset("""3398005 2997759 8100589 8203063 5302250 6266418
0678119 0901643 2314419 2775405 2889626 3798896
7297970 6815543 5809727 0613080 1377848 2381761
1066839 1182412 2326012 3912267 3147286 7078476 7884237
2612596 0821068 0254850 6573390 8919636 0930109 1785175 5710253""".split())
SOURCE_PINS = {
    'admin': {'ops/bin/coloring-pages-admin-publish': '4d58cbb0754ed34289a0083d7302019dd6972d9aeae5cfb9e1107cbaf705c0ab'},
    'classification': {'scripts/ausmalwiese_catalog_classification_apply_v1.py': 'ec89f71ef83126daa59eb3bb2d0d7d8165acd76cac7cbbaf6931e25bf7b9f122'},
    'category-topic-projection': {'scripts/ausmalwiese_category_topic_public_projection_v1.py': '9ba5589a356a1b1910643fa7abbdf670e6dfe1d66e3c21834baaa22b211845c2'},
    'taxonomy-expansion': {'scripts/ausmalwiese_taxonomy_expansion_apply_v1.py': '59da303548bf162776cabe82273aa086f10fe3c8b8a12317990239dd2c277e62'},
    'bulk-links': {'scripts/ausmalwiese-category-topic-links-bulk-v1.py': '1792d307ac0d207e87f556e9f79a01cbadabd62a6cb4abc9edd474dcf4410363'},
    'drive-ingest-pinned': {'ops/bin/coloring-pages-drive-ingest': '4f82c0fdc2b3dd91838e3e27fc36376cde214fa07a0d14341180d4920ee1d4bc'},
    'sitemap-publish-pinned': {'ops/bin/coloring-pages-sitemap-publish': 'b018f3fa22823c16286d103e0e917072366acde2db02cd1064a092cdb94edda5'},
    'sitemap-writer-gate-pinned': {'ops/bin/ausmalwiese-sitemap-writer-gate': '08bacc438f2899fca7e2cb390496e6a70720d9a38889bf4f3cd5c5ce864d65f5'},
    'catalog-hide-pinned': {'ops/bin/ausmalwiese-catalog-hide': 'c0f07af093369776326bfdbea5fc1d8721750e9d2d47d08b0184b9461cbaff28'},
    'catalog-hide-alphabet-pinned': {'ops/bin/ausmalwiese-catalog-hide-alphabet-nr-20261021': '52f6d22837c8affc9346dc92fc973b7607b0b57e3828682ac39c34390f39041e'},
    'catalog-hide-alphabet-stale-sitemap-pinned': {'ops/bin/ausmalwiese-catalog-hide-alphabet-nr-stale-sitemap-20261021': 'd5f60978c5690a2461c7aee61ac2506dcad3eae9aea525eac09f7096ffd9d081'},
    'backup-and-restore': {'ops/bin/rpi5-backup': '5ca85ae53bdf4fa3b99e21e1a30ddaa077d9e1791505b1e8389ee8587d011735', 'ops/bin/rpi5-backup-serialized': 'b9ead597ee420a90467205bb169808543dc01626c3b37b8bf03d4125b41ca5ca'},
    'direct-importer-and-other-writers': {},
}


def fixture_directory(root, relative):
    path = root / relative
    require(path.is_relative_to(root) and path.resolve(strict=True) == path, 'unsafe fixture directory')
    for ancestor in (path, *path.parents):
        if ancestor == root.parent:
            break
        info = ancestor.lstat()
        require(stat.S_ISDIR(info.st_mode) and not stat.S_IMODE(info.st_mode) & 0o022
                and (info.st_uid, info.st_gid) == (os.geteuid(), os.getegid()), 'unsafe fixture ancestor')
    return path


def layout(lock):
    root = pub.fixture_root_for_lock(lock)
    require(stat.S_IMODE(fixture_directory(root, LEDGER).lstat().st_mode) == 0o700, 'private ledger mode')
    # The existing guard location is the sole candidate. Never activate a second root.
    for name in ('reservations', ROOT_NAME, 'reservation'):
        require(missing(root / LEDGER / name), 'alternate reservation location')
    return root


def source_pins():
    for sources in SOURCE_PINS.values():
        for path, digest in sources.items():
            raw = (REPO / path).read_bytes()
            require(pub.sha(raw) == digest, 'participant source drift')
    return SOURCE_PINS


def participant_inventory(evidence):
    """Strict fixture attestations; never accepts installed or unknown reachability."""
    pins = source_pins()
    require(type(evidence) is dict and set(evidence) == set(PARTICIPANTS), 'participant coverage')
    result = {}
    for name, status in PARTICIPANTS.items():
        expected = {'scope': 'SYNTHETIC_ONLY', 'status': status, 'sources': pins[name],
                    'reachable': status == 'GUARDED', 'writer_contract_sha256': WRITER_SOURCE}
        require(evidence[name] == expected and type(evidence[name]['reachable']) is bool, 'participant unresolved')
        result[name] = {'status': status, 'evidence_sha256': pub.sha(pub.canonical(expected))}
    return result


def executor_identity():
    paths = [Path(__file__), Path(writer.__file__), Path(pub.__file__), Path(reservation.__file__)]
    return 'sha256:' + pub.sha(pub.canonical({p.name: pub.sha(p.read_bytes()) for p in paths}))


def state_snapshot(root, manifest, *, current_job=None):
    """Read exact catalogue, registries, all target slot identities and prior committed history."""
    raw = pub.read_fixed(root, 'public/catalog.json', writer.MAX_CATALOG)
    entries = pub.parse_catalog(raw)
    activity, index = manifest['activity_id'], manifest['page_index']
    selected = [entry for entry in entries if entry['id'] == activity]
    require(len(selected) == 1, 'target absent')
    entry = selected[0]
    pub.slot_paths(entry)
    require(type(index) is int and 1 <= index <= len(entry['pages']) and activity not in EXCLUDED, 'target ineligible')
    fixture_directory(root, 'state/admin-publish/archive')
    require(missing(root / f'state/admin-publish/archive/{activity}.json'), 'archived target')
    state = root / LEDGER
    history = writer.scan_history(root, state, fixture_directory(root, LEDGER + '/requests'), current_job=current_job)
    slots = [writer.slot_identity(root, state, activity, i, page, entry['thumb'], history=history)
             for i, page in enumerate(entry['pages'], 1)]
    require(sum(v['size_bytes'] for slot in slots for v in slot.values()) <= pub.MAX_MEDIA_TOTAL, 'target byte budget')
    registries = {k + '_sha256': pub.sha(pub.read_fixed(root, f'public/{k}.json', writer.MAX_MANIFEST))
                  for k in ('categories', 'topics')}
    return raw, entry, slots, registries, history


def history_identity(history):
    return pub.sha(pub.canonical([[list(k), value] for k, value in sorted(history.items())]))


def confirm(root, manifest, inventory, expected_executor, eligible_ids):
    request_id = manifest.get('request_id')
    require(writer.matches(writer.REQUEST, request_id), 'request ID')
    writer.validate_request(manifest, request_id)
    require(type(eligible_ids) is frozenset and eligible_ids == frozenset({manifest['activity_id']}), 'fixture eligibility')
    directory = f'{ADMIN}/{request_id}'
    require(stat.S_IMODE(fixture_directory(root, directory).lstat().st_mode) == 0o700, 'private request mode')
    require(all(stat.S_IMODE((root / directory / name).lstat().st_mode) == 0o600 for name in ('request.json', 'prepared.png')), 'private request file mode')
    record = writer.decode(pub.read_fixed(root, directory + '/request.json', writer.MAX_MANIFEST))
    raw, entry, slots, registries, history = state_snapshot(root, manifest)
    require(not history, 'single coordinated execution fixture requires empty prior history')
    index = manifest['page_index']
    expected = {k: manifest[k] for k in ('request_id', 'activity_id', 'page_index', 'catalog_sha256')}
    expected.update(state='DISPATCHING', old_preview=entry['pages'][index-1]['preview'], manifest=manifest)
    require(record == expected, 'ADMIN confirmation state mismatch')
    prepared = pub.read_fixed(root, directory + '/prepared.png', writer.MAX_FILE)
    require(pub.sha(raw) == manifest['catalog_sha256'] and all(manifest[k] == v for k, v in registries.items())
            and {k: slots[index-1][k] for k in manifest['old']} == manifest['old']
            and writer.identity(prepared) == manifest['prepared'], 'confirmed identity drift')
    require(expected_executor == executor_identity(), 'executor source drift')
    require(missing(root / LEDGER / 'requests' / request_id), 'writer request already attempted')
    manifest_raw = writer.encoded(manifest)
    binding = {k: manifest[k] for k in ('request_id', 'activity_id', 'page_index', 'catalog_sha256')}
    binding.update(manifest_sha256=pub.sha(manifest_raw), prepared_sha256=manifest['prepared']['sha256'],
                   prepared_bytes=manifest['prepared']['size_bytes'], executor_digest=expected_executor,
                   inventory_sha256=digest_record(inventory))
    confirmation = {'schema': 'fixture-admin-confirmation-v1', 'binding': binding, 'record': record,
                    'slots': slots, 'history_sha256': history_identity(history), 'writer_source_sha256': WRITER_SOURCE}
    return binding, confirmation, manifest_raw, prepared, raw, entry


def fixture_derivatives(master, index):
    # Deliberately non-image fixture bytes. The real writer derives validated A4 assets.
    return {'master': master, **{role: b'fixture-' + role.encode() + b':' + pub.sha(master).encode()
                                for role in ('print', 'preview', 'thumb') if role != 'thumb' or index == 1}}


def stage_paths(manifest):
    token, activity, index = (manifest[k] for k in ('request_id', 'activity_id', 'page_index'))
    return f'{LEDGER}/staged/{token}.json', f'inbox/replacement-{token}-{activity}-{index}.png'


def child_commit(root, store, binding, manifest, prepared, fault):
    before = state_snapshot(root, manifest)
    old_raw, entry, slots, _, _ = before
    store.check()
    activity, index, token = (manifest[k] for k in ('activity_id', 'page_index', 'request_id'))
    payload = fixture_derivatives(prepared, index)
    identities = {role: writer.identity(raw) for role, raw in payload.items()}
    if identities == slots[index-1]:
        return {'status': 'NO_CHANGE'}
    require(identities['print'] != slots[index-1]['print'], 'fixture print collision')
    names = {'master': f'source-{index}-{identities["master"]["sha256"]}.png'}
    for role in identities.keys() - {'master'}:
        stem = role if role == 'thumb' else f'{role}-{index}'
        ext = 'png' if role == 'print' else 'webp'
        names[role] = f'{stem}-{identities[role]["sha256"]}.{ext}'
    pointers = {role: f'/media/{activity}/{name}' for role, name in names.items() if role != 'master'}
    prior = {k: entry['pages'][index-1][k] for k in ('print', 'preview')}
    if index == 1:
        prior['thumb'] = entry['thumb']
    record = dict(activity_id=activity, page_index=index, request_id=token, pointers=pointers,
                  identities=identities, source_filename=names['master'], prior_pointers=prior,
                  prior_catalog_sha256=manifest['catalog_sha256'])
    writer.validate_record(record, activity, index, identities['print']['sha256'])
    entries = writer.decode(old_raw)
    target = next(e for e in entries if e['id'] == activity)
    target['pages'][index-1].update({k: pointers[k] for k in ('print', 'preview')})
    if index == 1:
        target.update(pointers)
    new_raw = writer.encoded(entries)
    receipt = {'status': 'COMMITTED_LOCAL_ONLY', 'catalog_sha256': pub.sha(new_raw)}
    intent = dict(manifest_sha256=binding['manifest_sha256'], request=manifest, record=record,
                  old_catalog_sha256=binding['catalog_sha256'], candidate_catalog_sha256=receipt['catalog_sha256'])
    pub.catalog_delta(old_raw, new_raw, binding, dict(outcome='COMMITTED', catalog_sha256=receipt['catalog_sha256']))
    job = root / LEDGER / 'requests' / token
    private = root / LEDGER / activity / str(index)
    for parent in (root / LEDGER / activity, private):
        if missing(parent):
            parent.mkdir(mode=0o700)
            fsync_dir(parent.parent)
        fixture_directory(root, parent.relative_to(root))
    store.check()
    job.mkdir(mode=0o700)
    fsync_dir(job.parent)
    pub.write_once(job / 'intent.json', writer.encoded(intent))
    if fault == 'BEFORE_COMMIT':
        raise RuntimeError('synthetic precommit failure')
    for name, raw in (('manifest.json', writer.encoded(manifest)), ('old_catalog.json', old_raw), ('catalog.json', new_raw)):
        pub.write_once(job / name, raw)
    store.check()
    for role, name in names.items():
        dest = root / (f'originals/{activity}/{name}' if role == 'master' else 'public' + pointers[role])
        fixture_directory(root, dest.parent.relative_to(root))
        pub.write_once(job / name, payload[role])
        pub.write_once(dest, payload[role])
    pub.write_once(private / (identities['print']['sha256'] + '.json'), writer.encoded(record))
    candidate = root / 'public/.fixture-catalog-next'
    pub.write_once(candidate, new_raw)
    store.check()
    require(state_snapshot(root, manifest, current_job=job) == before, 'writer inputs drift before commit')
    staged, inbox = stage_paths(manifest)
    require(pub.read_fixed(root, staged) == writer.encoded(manifest) and pub.read_fixed(root, inbox) == prepared
            and pub.read_fixed(root, 'public/.fixture-catalog-next') == new_raw, 'writer staged bytes drift')
    store.check()
    os.replace(candidate, root / 'public/catalog.json')
    fsync_dir(root / 'public')
    if fault == 'AFTER_COMMIT':
        raise RuntimeError('synthetic postcommit failure')
    pub.write_once(job / 'committed.json', writer.encoded(receipt))
    return receipt


def worker(lock, binding, plan, evidence, eligible_ids, fault):
    root = layout(lock)
    require(fault in (None, 'BEFORE_COMMIT', 'AFTER_COMMIT'), 'fixture fault selector')
    with locked_store(lock, os.geteuid(), os.getegid()) as store:
        current = store.load()
        require(current['binding'] == binding and current['phase'] == 'DISPATCH_INTENT'
                and current['evidence']['dispatch_sha256'] == pub.sha(pub.canonical(plan)), 'dispatch intent mismatch')
        manifest = writer.decode(pub.read_fixed(root, 'staging/manifest.json', writer.MAX_MANIFEST))
        actual, confirmation, manifest_raw, prepared, old_raw, _ = confirm(root, manifest, participant_inventory(evidence),
                                                                            binding['executor_digest'], eligible_ids)
        require(actual == binding and pub.canonical(confirmation) == pub.read_fixed(root, 'staging/confirmation.json', pub.MAX_PLAN)
                and pub.sha(pub.canonical(confirmation)) == plan['confirmation_sha256'], 'worker confirmation drift')
        staged, inbox = stage_paths(manifest)
        require(pub.read_fixed(root, staged) == manifest_raw and pub.read_fixed(root, inbox) == prepared
                and pub.read_fixed(root, 'staging/old-catalog.json') == old_raw
                and pub.read_fixed(root, 'staging/plan.json', pub.MAX_PLAN) == pub.canonical(plan)
                and pub.read_fixed(root, 'staging/prior.xml') == pub.read_fixed(root, 'public/sitemap.xml')
                and pub.sha(pub.read_fixed(root, 'staging/prior.xml')) == plan['prior_sitemap_sha256'], 'worker staged input drift')
        require(store.root == root / RESERVATION, 'reservation layout mismatch')
        pub.write_once(root / 'staging/worker-start.json', pub.canonical({'binding': binding, 'plan_sha256': pub.sha(pub.canonical(plan))}))
        receipt = child_commit(root, store, binding, manifest, prepared, fault)
        store.check()
        pub.write_once(root / 'staging/worker-result.json', writer.encoded(receipt))


def reconcile(root, store, binding, plan, confirmation, manifest, receipt):
    records = store.history()
    require(len(records) >= 2 and records[-1]['binding'] == binding
            and records[1]['evidence']['dispatch_sha256'] == pub.sha(pub.canonical(plan)), 'local phase drift')
    require(confirmation['binding'] == binding and confirmation['record']['manifest'] == manifest
            and confirmation['writer_source_sha256'] == WRITER_SOURCE and executor_identity() == binding['executor_digest'], 'confirmation binding drift')
    raw, entry, slots, registries, history = state_snapshot(root, manifest)
    token, index = manifest['request_id'], manifest['page_index']
    staged, inbox = stage_paths(manifest)
    require(pub.sha(pub.read_fixed(root, staged)) == binding['manifest_sha256']
            and writer.identity(pub.read_fixed(root, inbox)) == manifest['prepared']
            and all(manifest[k] == v for k, v in registries.items()), 'reconcile input drift')
    directory = f'{ADMIN}/{token}'
    require(writer.decode(pub.read_fixed(root, directory + '/request.json', writer.MAX_MANIFEST)) == confirmation['record']
            and writer.identity(pub.read_fixed(root, directory + '/prepared.png', writer.MAX_FILE)) == manifest['prepared'], 'ADMIN staging drift')
    job = root / LEDGER / 'requests' / token
    if receipt == {'status': 'NO_CHANGE'}:
        require(missing(job) and slots == confirmation['slots'] and history_identity(history) == confirmation['history_sha256'], 'no-change drift')
        outcome = 'NO_CHANGE'
    else:
        require(receipt == {'status': 'COMMITTED_LOCAL_ONLY', 'catalog_sha256': pub.sha(raw)}, 'writer result mismatch')
        require(writer.decode(pub.read_fixed(root, job.relative_to(root) / 'committed.json')) == receipt, 'writer receipt missing')
        key, value = writer.validate_prior_job(root, root / LEDGER, job)
        require(history.get(key) == value and value[1] == manifest and key[:2] == (binding['activity_id'], index), 'writer record binding')
        previous = dict(history)
        del previous[key]
        require(history_identity(previous) == confirmation['history_sha256'] and slots[index-1]['master'] == manifest['prepared']
                and slots[:index-1] + slots[index:] == confirmation['slots'][:index-1] + confirmation['slots'][index:], 'history or other slot drift')
        outcome = 'COMMITTED'
    local = dict(outcome=outcome, catalog_sha256=pub.sha(raw))
    old_paths, _, _ = pub.catalog_delta(pub.read_fixed(root, 'staging/old-catalog.json'), raw, binding, local)
    require(set(plan['old_media']) == set(old_paths), 'old media coverage')
    budget = pub.MAX_MEDIA_TOTAL
    for url in old_paths:
        data = pub.read_fixed(root, 'public' + url, min(writer.MAX_FILE, budget))
        budget -= len(data)
        require(pub.fixture_identity(data) == plan['old_media'][url], 'retained media drift')
    require(pub.sha(pub.read_fixed(root, 'staging/confirmation.json')) == plan['confirmation_sha256'], 'confirmation drift')
    store.check()
    return local


def verify_execution_receipt(root, store, binding, plan):
    """Recheck local evidence at every subsequent publication/terminal phase."""
    require(layout(store.path) == root, 'fixture layout drift')
    source_pins()
    local = store.history()[2]['evidence']
    require(pub.read_fixed(root, 'staging/plan.json', pub.MAX_PLAN) == pub.canonical(plan)
            and pub.sha(pub.read_fixed(root, 'staging/prior.xml')) == plan['prior_sitemap_sha256']
            and pub.read_fixed(root, 'staging/result-catalog.json') == pub.read_fixed(root, 'public/catalog.json'),
            'retained execution inputs drift')
    confirmation_raw = pub.read_fixed(root, 'staging/confirmation.json', pub.MAX_PLAN)
    confirmation = writer.decode(confirmation_raw)
    result_raw = pub.read_fixed(root, 'staging/worker-result.json', writer.MAX_MANIFEST)
    termination_raw = pub.read_fixed(root, 'staging/termination.json', writer.MAX_MANIFEST)
    require(pub.sha(confirmation_raw) == plan['confirmation_sha256']
            and pub.sha(result_raw) == local['writer_receipt_sha256']
            and pub.sha(termination_raw) == local['termination_sha256'], 'execution evidence drift')
    termination = writer.decode(termination_raw)
    require(type(termination) is dict and set(termination) == {'request_id', 'pid', 'exitcode', 'plan_sha256', 'receipt_sha256'}
            and type(termination['pid']) is int and termination['pid'] > 0 and type(termination['exitcode']) is int
            and termination['exitcode'] == 0 and termination['request_id'] == binding['request_id']
            and termination['plan_sha256'] == pub.sha(pub.canonical(plan)) and termination['receipt_sha256'] == pub.sha(result_raw), 'termination evidence mismatch')
    require(pub.read_fixed(root, 'staging/worker-start.json') == pub.canonical({'binding': binding, 'plan_sha256': pub.sha(pub.canonical(plan))}), 'worker start drift')
    manifest_raw = pub.read_fixed(root, 'staging/manifest.json', writer.MAX_MANIFEST)
    require(pub.sha(manifest_raw) == binding['manifest_sha256'], 'manifest drift')
    manifest = writer.decode(manifest_raw)
    writer.validate_request(manifest, binding['request_id'])
    actual = reconcile(root, store, binding, plan, confirmation, manifest, writer.decode(result_raw))
    require(all(local[k] == v for k, v in actual.items()), 'local evidence drift')


class FixtureCoordinator:
    """Injectable ADMIN backend; fixed synthetic child only, never actual writer/Docker."""
    def __init__(self, lock, evidence, eligible_ids, expected_executor, candidate_module, capture, fault=None):
        self.lock, self.root = Path(lock), layout(lock)
        self.evidence, self.eligible_ids = evidence, eligible_ids
        self.expected_executor, self.candidate_module, self.capture = expected_executor, candidate_module, capture
        require(fault in (None, 'BEFORE_COMMIT', 'AFTER_COMMIT'), 'fixture fault selector')
        self.fault = fault

    def snapshot(self, entry, index):
        _, actual, slots, registries, _ = state_snapshot(self.root, {'activity_id': entry['id'], 'page_index': index})
        require(actual == entry and entry['id'] in self.eligible_ids, 'snapshot target mismatch')
        return {**registries, 'old': {k: slots[index-1][k] for k in ('master', 'print', 'preview')}}

    def execute(self, manifest, prepared_path):
        root = layout(self.lock)
        require(type(manifest) is dict and writer.matches(writer.REQUEST, manifest.get('request_id')), 'request ID')
        require(Path(prepared_path) == root / ADMIN / str(manifest.get('request_id')) / 'prepared.png', 'ADMIN prepared path')
        inventory = participant_inventory(self.evidence)
        with locked_store(self.lock, os.geteuid(), os.getegid()) as store:
            binding, confirmation, manifest_raw, prepared, old_raw, entry = confirm(root, manifest, inventory, self.expected_executor, self.eligible_ids)
            confirmation_raw = pub.canonical(confirmation)
            staged, inbox = stage_paths(manifest)
            paths = [staged, inbox, 'staging/manifest.json', 'staging/old-catalog.json', 'staging/confirmation.json',
                     'staging/worker-start.json', 'staging/worker-result.json', 'staging/termination.json',
                     'staging/plan.json', 'staging/prior.xml', 'staging/result-catalog.json']
            require(all(missing(root / path) for path in paths), 'prior dispatch evidence')
            for path in paths:
                fixture_directory(root, Path(path).parent)
            old_media = {url: pub.fixture_identity(pub.read_fixed(root, 'public' + url, writer.MAX_FILE)) for url in pub.slot_paths(entry)}
            prior_xml = pub.read_fixed(root, 'public/sitemap.xml')
            plan = dict(request_id=binding['request_id'], manifest_sha256=binding['manifest_sha256'],
                        confirmation_sha256=pub.sha(confirmation_raw), old_media=old_media,
                        prior_sitemap_sha256=pub.sha(prior_xml),
                        candidate_sitemap_sha256=pub.sha(pub.read_fixed(root, 'staging/candidate.xml')),
                        generator_sha256=pub.sha(pub.read_fixed(root, 'staging/generator.py')),
                        sitemap_executor_sha256=pub.sha(Path(self.candidate_module.__file__).read_bytes()))
            require(store.root == root / RESERVATION, 'reservation layout mismatch')
            store.reserve(binding, inventory)
            for path, raw in ((staged, manifest_raw), (inbox, prepared), ('staging/manifest.json', manifest_raw),
                              ('staging/old-catalog.json', old_raw), ('staging/confirmation.json', confirmation_raw),
                              ('staging/plan.json', pub.canonical(plan)), ('staging/prior.xml', prior_xml)):
                pub.write_once(root / path, raw)
            store.advance(binding, 'RESERVED', 'DISPATCH_INTENT', {'dispatch_sha256': pub.sha(pub.canonical(plan))})
        process = multiprocessing.get_context('spawn').Process(target=worker, args=(self.lock, binding, plan, self.evidence, self.eligible_ids, self.fault))
        process.start()
        process.join(20)
        require(process.exitcode == 0 and not process.is_alive(), 'fixture termination not proven')
        with locked_store(self.lock, os.geteuid(), os.getegid()) as store:
            require(layout(self.lock) == root and participant_inventory(self.evidence) == inventory and executor_identity() == binding['executor_digest'], 'preflight drift')
            result_raw = pub.read_fixed(root, 'staging/worker-result.json')
            receipt = writer.decode(result_raw)
            require(pub.read_fixed(root, 'staging/worker-start.json') == pub.canonical({'binding': binding, 'plan_sha256': pub.sha(pub.canonical(plan))}), 'worker start mismatch')
            termination = pub.canonical({'request_id': binding['request_id'], 'pid': process.pid, 'exitcode': process.exitcode,
                                         'plan_sha256': pub.sha(pub.canonical(plan)), 'receipt_sha256': pub.sha(result_raw)})
            require(store.load()['phase'] == 'DISPATCH_INTENT', 'dispatch phase drift')
            local = reconcile(root, store, binding, plan, confirmation, manifest, receipt)
            result_catalog = pub.read_fixed(root, 'public/catalog.json')
            require(pub.sha(result_catalog) == local['catalog_sha256'], 'result catalogue drift')
            pub.write_once(root / 'staging/result-catalog.json', result_catalog)
            pub.write_once(root / 'staging/termination.json', termination)
            store.advance(binding, 'DISPATCH_INTENT', 'LOCAL_VERIFIED', dict(local, writer_receipt_sha256=pub.sha(result_raw), termination_sha256=pub.sha(termination)))
        process.close()
        pub.prepare_sitemap(self.lock, binding, plan, self.candidate_module)
        pub.apply_sitemap(self.lock, binding, plan, self.candidate_module)
        pub.record_public(self.lock, binding, plan, self.candidate_module, self.capture)
        pub.release_verified(self.lock, binding, plan, self.candidate_module, self.capture)
        return 'NO_CHANGE' if local['outcome'] == 'NO_CHANGE' else 'VERIFIED'
