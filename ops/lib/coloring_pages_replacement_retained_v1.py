"""Validate complete terminal coordinator evidence in an isolated lifecycle snapshot."""
from pathlib import Path

import coloring_pages_replacement_execution_v1 as execution
import coloring_pages_sitemap_candidate_v1 as sitemap
from coloring_pages_replacement_execution_v1 import pub, reservation, writer
from coloring_pages_replacement_reservation_v1 import require

STAGING = frozenset('manifest.json old-catalog.json result-catalog.json confirmation.json plan.json prior.xml candidate.xml generator.py worker-start.json worker-result.json termination.json sitemap-apply-intent.json sitemap-apply-receipt.json'.split())


def raw(files, path):
    require(path in files, 'missing retained evidence')
    return files[path][1]


def private(files, path):
    require(path in files and files[path][0] == 0o600, 'private retained evidence mode')
    return raw(files, path)


def archive_paths(files, ident):
    """Called only with inventory already validated by lifecycle."""
    if 'staging/manifest.json' not in files:
        return set()
    manifest = writer.decode(raw(files, 'staging/manifest.json'))
    if manifest['activity_id'] != ident:
        return set()
    token = manifest['request_id']
    prefixes = ('staging/', f'{execution.ADMIN}/{token}/', f'{execution.RESERVATION}/{token}/')
    return {path for path in files if path.startswith(prefixes)} | set(execution.stage_paths(manifest))


def verify_retained(root, files, dirs, all_entries, history):
    """One terminal coordinated fixture, not a production or multi-request ledger."""
    retained = [p for p in dirs if str(Path(p).parent) == execution.RESERVATION]
    if not retained and 'staging' not in dirs and execution.ADMIN not in dirs:
        # Standalone legacy lifecycle fixtures retain their previous schema.
        return set()
    require(execution.layout(root / 'state/drive-ingest/.lock') == root, 'fixture root drift')
    require(len(retained) == 1, 'coordinated evidence requires one terminal reservation')
    chain = retained[0]
    token = Path(chain).name
    records = [reservation.decode(private(files, f'{chain}/{i}.json')) for i in range(len(reservation.PHASES))]
    binding = records[0]['binding']
    reservation.validate_binding(binding)
    require(token == binding['request_id'], 'retained request ID')
    for i, record in enumerate(records):
        reservation.validate_record(record, binding, i, records[:i])
    require(private(files, f'{chain}/current.json') == private(files, f'{chain}/5.json'), 'terminal pointer drift')
    inventory = reservation.decode(private(files, f'{chain}/inventory.json'))
    attestations = {name: {'scope': 'SYNTHETIC_ONLY', 'status': status, 'sources': execution.SOURCE_PINS[name],
                           'reachable': status == 'GUARDED', 'writer_contract_sha256': execution.WRITER_SOURCE}
                    for name, status in reservation.PARTICIPANTS.items()}
    require(inventory == execution.participant_inventory(attestations), 'retained participant evidence drift')
    reservation.validate_inventory(inventory, binding['inventory_sha256'])
    directory = f'{execution.ADMIN}/{token}'
    require(all(dirs.get(p) == 0o700 for p in ('staging', execution.ADMIN, directory)), 'private staging directory mode')
    paths = {f'staging/{name}' for name in STAGING} | {f'{directory}/request.json', f'{directory}/prepared.png'}
    for path in paths:
        private(files, path)
    def stage(name):
        return private(files, f'staging/{name}')
    manifest_raw = stage('manifest.json')
    manifest = writer.decode(manifest_raw)
    writer.validate_request(manifest, token)
    ident, index = manifest['activity_id'], manifest['page_index']
    require(ident not in execution.EXCLUDED and manifest_raw == writer.encoded(manifest), 'manifest shape or eligibility')
    staged, inbox = execution.stage_paths(manifest)
    paths |= {staged, inbox}
    prepared = private(files, f'{directory}/prepared.png')
    require(private(files, staged) == manifest_raw and private(files, inbox) == prepared
            and writer.identity(prepared) == manifest['prepared'], 'retained prepared bytes drift')
    expected_binding = {k: manifest[k] for k in ('request_id', 'activity_id', 'page_index', 'catalog_sha256')}
    expected_binding.update(manifest_sha256=pub.sha(manifest_raw), prepared_sha256=pub.sha(prepared),
                            prepared_bytes=len(prepared), executor_digest=execution.executor_identity(),
                            inventory_sha256=reservation.digest_record(inventory))
    require(binding == expected_binding, 'retained manifest binding drift')
    for name in ('categories', 'topics'):
        require(pub.sha(raw(files, f'public/{name}.json')) == manifest[f'{name}_sha256'], 'registry evidence drift')
    old_raw, new_raw = stage('old-catalog.json'), stage('result-catalog.json')
    local = records[2]['evidence']
    old_paths, new_paths, entry = pub.catalog_delta(old_raw, new_raw, binding, local)
    require({e['id']: e for e in pub.parse_catalog(new_raw)} == all_entries, 'catalogue/live/archive identity drift')
    old = next(e for e in pub.parse_catalog(old_raw) if e['id'] == ident)
    state = root / execution.LEDGER
    old_slots = [writer.slot_identity(root, state, ident, i, page, old['thumb'], history={})
                 for i, page in enumerate(old['pages'], 1)]
    require({k: old_slots[index-1][k] for k in manifest['old']} == manifest['old'], 'old approved slot drift')
    request = {k: manifest[k] for k in ('request_id', 'activity_id', 'page_index', 'catalog_sha256')}
    request.update(state='DISPATCHING', old_preview=old['pages'][index-1]['preview'], manifest=manifest)
    confirmation = {'schema': 'fixture-admin-confirmation-v1', 'binding': binding, 'record': request,
                    'slots': old_slots, 'history_sha256': execution.history_identity({}),
                    'writer_source_sha256': execution.WRITER_SOURCE}
    require(stage('confirmation.json') == pub.canonical(confirmation), 'retained confirmation drift')
    terminal = 'NO_CHANGE' if local['outcome'] == 'NO_CHANGE' else 'VERIFIED'
    require(writer.decode(private(files, f'{directory}/request.json')) == dict(request, state=terminal),
            'ADMIN result missing or unresolved')
    media = {}
    budget = pub.MAX_MEDIA_TOTAL
    for url, version in (old_paths | new_paths).items():
        content = raw(files, 'public' + url)
        budget -= len(content)
        require(budget >= 0 and (version is None or pub.sha(content) == version), 'retained media identity drift')
        media[url] = content
    generator = stage('generator.py')
    prior_xml, xml = stage('prior.xml'), stage('candidate.xml')
    require(sitemap.generator_blob(generator) == pub.CANDIDATE_GENERATOR_BLOB, 'retained generator pin drift')
    try:
        sitemap.validate_xml(prior_xml, sitemap.expected_previews(pub.parse_catalog(old_raw)))
        sitemap.validate_xml(xml, sitemap.expected_previews(pub.parse_catalog(new_raw)))
    except sitemap.Block as exc:
        raise reservation.Block('retained sitemap validation failed') from exc
    require(raw(files, 'public/sitemap.xml') == xml, 'retained sitemap bytes drift')
    plan = dict(request_id=token, manifest_sha256=pub.sha(manifest_raw), confirmation_sha256=pub.sha(stage('confirmation.json')),
                old_media={url: pub.fixture_identity(media[url]) for url in old_paths},
                prior_sitemap_sha256=pub.sha(prior_xml), candidate_sitemap_sha256=pub.sha(xml),
                generator_sha256=pub.sha(generator), sitemap_executor_sha256=pub.sha(Path(sitemap.__file__).read_bytes()))
    plan_raw = pub.canonical(plan)
    require(stage('plan.json') == plan_raw and records[1]['evidence']['dispatch_sha256'] == pub.sha(plan_raw), 'retained dispatch plan drift')
    require(stage('worker-start.json') == pub.canonical({'binding': binding, 'plan_sha256': pub.sha(plan_raw)}), 'retained start evidence drift')
    # Independently rederive exact PNG/WebP bytes with the pinned actual writer.
    # No staged executable or synthetic derivative substitution is accepted.
    identities = {role: writer.identity(content) for role, content in execution.actual_derivatives(prepared, index).items()}
    result = {'status': 'NO_CHANGE'}
    if terminal == 'NO_CHANGE':
        require(not history and identities == old_slots[index-1], 'no-change history or derivative drift')
    else:
        require(len(history) == 1, 'coordinated fixture history is not single execution')
        key = (ident, index, identities['print']['sha256'])
        require(key in history, 'missing coordinated writer history')
        record, saved_manifest, _ = history[key]
        require(record['request_id'] == token and saved_manifest == manifest and record['identities'] == identities,
                'retained writer identity drift')
        job = f'{execution.LEDGER}/requests/{token}'
        result = {'status': 'COMMITTED_LOCAL_ONLY', 'catalog_sha256': pub.sha(new_raw)}
        require(raw(files, f'{job}/manifest.json') == manifest_raw and raw(files, f'{job}/old_catalog.json') == old_raw
                and raw(files, f'{job}/catalog.json') == new_raw and raw(files, f'{job}/committed.json') == writer.encoded(result),
                'retained job receipt drift')
    require(stage('worker-result.json') == writer.encoded(result), 'retained result drift')
    termination = writer.decode(stage('termination.json'))
    require(type(termination) is dict and type(termination.get('pid')) is int and termination['pid'] > 0
            and stage('termination.json') == pub.canonical({'request_id': token, 'pid': termination['pid'], 'exitcode': 0,
                                                            'plan_sha256': pub.sha(plan_raw), 'receipt_sha256': pub.sha(stage('worker-result.json'))}),
            'retained termination drift')
    require(local['writer_receipt_sha256'] == pub.sha(stage('worker-result.json'))
            and local['termination_sha256'] == pub.sha(stage('termination.json')), 'retained local evidence drift')
    require(records[3]['evidence'] == pub.sitemap_evidence(plan, local)
            and stage('sitemap-apply-intent.json') == pub.sitemap_intent(binding, plan)
            and stage('sitemap-apply-receipt.json') == pub.sitemap_receipt(binding, plan), 'retained sitemap receipt drift')
    orders = {'detail': [page['preview'] for page in entry['pages']], 'print': [page['print'] for page in entry['pages']],
              'zip': [page['print'] for page in entry['pages']]}
    evidence = {'request_id': token, 'catalog_sha256': pub.sha(new_raw), 'sitemap_sha256': pub.sha(xml),
                'responses': {url: pub.fixture_identity(content) for url, content in {'/catalog.json': new_raw, '/sitemap.xml': xml, **media}.items()},
                'orders': orders}
    public = {'catalog_sha256': pub.sha(new_raw), 'sitemap_sha256': pub.sha(xml), 'public_evidence_sha256': pub.sha(pub.canonical(evidence))}
    require(records[4]['evidence'] == public and records[5]['evidence'] == {'terminal_evidence_sha256': pub.sha(pub.canonical(public))},
            'retained public or terminal evidence drift')
    return paths
