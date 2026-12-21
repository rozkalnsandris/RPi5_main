"""Independent composable v2 verifier; never imports the counterpart history verifier."""
from pathlib import Path
import re

import coloring_pages_replacement_execution_v2 as execution
import coloring_pages_sitemap_candidate_v1 as sitemap
from coloring_pages_replacement_execution_v1 import pub, reservation, writer
from coloring_pages_replacement_reservation_v1 import require

STAGING = frozenset('manifest.json old-catalog.json result-catalog.json confirmation.json plan.json prior.xml candidate.xml generator.py worker-start.json worker-result.json termination.json sitemap-apply-intent.json sitemap-apply-receipt.json categories.json topics.json'.split())


def raw(files, path):
    require(path in files, 'missing retained evidence')
    return files[path][1]


def private(files, path):
    require(path in files and files[path][0] == 0o600, 'private retained evidence mode')
    return raw(files, path)



EMPTY_PREFIX = pub.sha(pub.canonical([]))


def history_identity(history):
    return pub.sha(pub.canonical([[list(k), v[2]] for k, v in sorted(history.items())]))


def legacy_safe_print(root, activity, index, url):
    """Read-only recognition of the retired print-only A4-safe migration."""
    if not isinstance(url, str) or '-a4-safe-' not in url:
        return False
    stem = 'print' if index is None else f'print-{index}'
    match = re.fullmatch(rf'/media/{re.escape(activity)}/{stem}-a4-safe-({writer.HASH})\.png', url)
    require(writer.matches(r'[a-z0-9]+(?:-[a-z0-9]+)*', activity) and match is not None
            and root is not None, 'historical A4-safe print path')
    require(pub.sha(writer.read_bytes(root/'public'/url[1:])) == match[1],
            'historical A4-safe print identity mismatch')
    return True


def legacy_single_media(root, activity, role, url):
    """Validate historical single-page derivatives; not replacement history."""
    if not isinstance(url, str) or role not in ('print', 'preview'):
        return False
    stem, suffix = ('print-a4', 'png') if role == 'print' else ('preview', 'webp')
    if not re.search(rf'/{stem}-{writer.HASH}', url):
        return False
    match = re.fullmatch(rf'/media/{re.escape(activity)}/{stem}-({writer.HASH})\.{suffix}', url)
    require(writer.matches(r'[a-z0-9]+(?:-[a-z0-9]+)*', activity) and match is not None
            and root is not None, 'historical single media path')
    require(pub.sha(writer.read_bytes(root/'public'/url[1:])) == match[1],
            'historical single media identity mismatch')
    return True


def verify_tips(entries, history, *, root=None):
    tips = {}
    parents = set()
    for (activity, index, digest), (record, _, _) in history.items():
        parent = (activity, index, record['prior_pointers']['print'])
        require(parent not in parents, 'forked committed history')
        parents.add(parent)
    for (activity, index, digest), (record, _, _) in history.items():
        if (activity, index, record['pointers']['print']) not in parents:
            require((activity,index) not in tips, 'forked current tip')
            tips[activity,index] = record['pointers']
    for entry in entries:
        activity = entry['id']
        if 'pages' not in entry:
            require(not any(a == activity for a, _ in tips), 'lost activity slots')
            legacy = {
                'print': legacy_safe_print(root, activity, None, entry.get('print'))
                         or legacy_single_media(root, activity, 'print', entry.get('print')),
                'preview': legacy_single_media(root, activity, 'preview', entry.get('preview')),
            }
            require(not any(isinstance(entry.get(k), str) and re.search(
                rf'-{writer.HASH}\.(?:png|webp)', entry[k])
                for k in ('print','preview','thumb') if not legacy.get(k)),
                'current version lacks committed tip')
            continue
        pages = entry['pages']
        require(type(pages) is list and 2 <= len(pages) <= 12, 'activity page count')
        require(type(pages[0]) is dict and all(entry.get(k) == pages[0].get(k)
                for k in ('print', 'preview')), 'alias drift')
        has_history = any(a == activity for a, _ in tips)
        has_legacy = False
        for i, page in enumerate(pages, 1):
            require(type(page) is dict and all(type(page.get(k)) is str for k in ('print','preview')),
                    'page shape')
            expected = tips.pop((activity,i), None)
            if expected is None:
                legacy = legacy_safe_print(root, activity, i, page['print'])
                require(not legacy or not has_history, 'historical A4-safe print has replacement history')
                has_legacy |= legacy
                expected = {
                    'print': page['print'] if legacy else f'/media/{activity}/print-{i}.png',
                    'preview': f'/media/{activity}/preview-{i}.webp',
                    **({'thumb': f'/media/{activity}/thumb.webp'} if i == 1 else {})}
            actual = {k:page[k] for k in ('print','preview')}
            if i == 1:
                actual['thumb'] = entry['thumb']
            require(actual == expected, 'current slot not unique committed tip')
        # Only the historical grammar can admit a noncanonical activity ID.
        require(writer.matches(writer.ID, activity) or has_legacy, 'activity ID')
    require(not tips, 'missing current history activity or slot')


def archive_paths(files, ident):
    paths = set()
    for path in files:
        if path.startswith('staging/') and path.endswith('/manifest.json'):
            manifest = writer.decode(raw(files,path))
            if manifest['activity_id'] == ident:
                token = manifest['request_id']
                prefixes = (f'staging/{token}/', f'{execution.ADMIN}/{token}/',
                            f'{execution.RESERVATION}/{token}/')
                paths |= {p for p in files if p.startswith(prefixes)} | set(execution.stage_paths(manifest))
    return paths


def verify_request(root, files, dirs, history, accepted, checkpoint, chain, token, *, production=None):
    records = [reservation.decode(private(files, f'{chain}/{i}.json')) for i in range(len(reservation.PHASES))]
    binding = records[0]['binding']
    reservation.validate_binding(binding)
    require(token == binding['request_id'], 'retained request ID')
    for i, record in enumerate(records):
        reservation.validate_record(record, binding, i, records[:i])
    require(private(files, f'{chain}/current.json') == private(files, f'{chain}/5.json'), 'terminal pointer drift')
    inventory = reservation.decode(private(files, f'{chain}/inventory.json'))
    # The inventory is historical evidence from dispatch time.  Participant
    # pins legitimately change afterwards (every ADMIN deploy rebinds the
    # admin pin and rewrites the attestation, which changes every
    # evidence hash), so equality with the *current* inventory must not
    # be required: that made every retained chain unverifiable after the
    # next deploy and blocked all further replacements.  The inventory
    # stays bound by the reservation chain: validate_inventory checks
    # its schema, participant statuses and its digest against the
    # binding, and the binding itself is hash-chained in every record
    # and in the staged confirmation.
    reservation.validate_inventory(inventory, binding['inventory_sha256'])
    admin_base = execution.ADMIN if production is None else production.admin_base
    directory = f'{admin_base}/{token}'
    stage_dir = f'staging/{token}'
    require(all(dirs.get(p) == 0o700 for p in ('staging', stage_dir, admin_base, directory)), 'private staging directory mode')
    paths = {f'{stage_dir}/{name}' for name in STAGING} | {f'{directory}/request.json', f'{directory}/prepared.png'}
    limits={'manifest.json':writer.MAX_MANIFEST,'old-catalog.json':writer.MAX_CATALOG,
            'result-catalog.json':writer.MAX_CATALOG,
            'confirmation.json':pub.MAX_PLAN,'plan.json':pub.MAX_PLAN,'prior.xml':pub.MAX_BYTES,
            'candidate.xml':pub.MAX_BYTES,'generator.py':100_000,'worker-start.json':pub.MAX_PLAN,
            'worker-result.json':writer.MAX_MANIFEST,'termination.json':writer.MAX_MANIFEST,
            'sitemap-apply-intent.json':pub.MAX_PLAN,'sitemap-apply-receipt.json':pub.MAX_PLAN,
            'categories.json':writer.MAX_MANIFEST,'topics.json':writer.MAX_MANIFEST,
            'request.json':writer.MAX_MANIFEST,'prepared.png':writer.MAX_FILE}
    for path in paths:
        require(len(private(files,path))<=limits[Path(path).name], 'retained file bound')
    def stage(name):
        return private(files, f'{stage_dir}/{name}')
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
    # executor_digest is likewise historical: it hashes the replacement
    # library at dispatch time, so a later library update must not make
    # retained chains unverifiable.  Its format is validated by
    # validate_binding and the value is bound by the record chain and
    # the staged confirmation, so it is carried over, not recomputed.
    expected_binding.update(manifest_sha256=pub.sha(manifest_raw), prepared_sha256=pub.sha(prepared),
                            prepared_bytes=len(prepared), executor_digest=binding['executor_digest'],
                            inventory_sha256=reservation.digest_record(inventory))
    require(binding == expected_binding, 'retained manifest binding drift')
    for name in ('categories', 'topics'):
        require(pub.sha(stage(f'{name}.json')) == manifest[f'{name}_sha256'], 'registry evidence drift')
    old_raw, new_raw = stage('old-catalog.json'), stage('result-catalog.json')
    local = records[2]['evidence']
    old_paths, new_paths, entry = pub.catalog_delta(old_raw, new_raw, binding, local)
    verify_tips(pub.parse_catalog(old_raw), accepted, root=root)
    old = next(e for e in pub.parse_catalog(old_raw) if e['id'] == ident)
    state = root / execution.LEDGER
    old_slots = [writer.slot_identity(root, state, ident, i, page, old['thumb'], history=accepted)
                 for i, page in enumerate(old['pages'], 1)]
    require({k: old_slots[index-1][k] for k in manifest['old']} == manifest['old'], 'old approved slot drift')
    request = {k: manifest[k] for k in ('request_id', 'activity_id', 'page_index', 'catalog_sha256')}
    request.update(state='DISPATCHING', old_preview=old['pages'][index-1]['preview'], manifest=manifest)
    confirmation = {'schema': ('fixture-admin-confirmation-v2' if production is None else production.schema), 'binding': binding, 'record': request,
                    'slots': old_slots, 'history_sha256': history_identity(accepted),
                    'writer_source_sha256': (execution.WRITER_SOURCE if production is None else production.writer_source), 'prefix_sha256': checkpoint}
    require(stage('confirmation.json') == pub.canonical(confirmation), 'retained confirmation drift')
    terminal = 'NO_CHANGE' if local['outcome'] == 'NO_CHANGE' else 'VERIFIED'
    require(writer.decode(private(files, f'{directory}/request.json')) == dict(request, state=terminal),
            'ADMIN result missing or unresolved')
    if production is not None:
        production.check_admin(token, dict(request,state=terminal), prepared)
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
    plan = dict(prefix_sha256=checkpoint, request_id=token, manifest_sha256=pub.sha(manifest_raw), confirmation_sha256=pub.sha(stage('confirmation.json')),
                old_media={url: pub.fixture_identity(media[url]) for url in old_paths},
                prior_sitemap_sha256=pub.sha(prior_xml), candidate_sitemap_sha256=pub.sha(xml),
                generator_sha256=pub.sha(generator), sitemap_executor_sha256=pub.sha(Path(sitemap.__file__).read_bytes()))
    plan_raw = pub.canonical(plan)
    require(stage('plan.json') == plan_raw and records[1]['evidence']['dispatch_sha256'] == pub.sha(plan_raw), 'retained dispatch plan drift')
    require(stage('worker-start.json') == pub.canonical({'binding': binding, 'plan_sha256': pub.sha(plan_raw), 'prefix_sha256': checkpoint}), 'retained start evidence drift')
    # Independently rederive exact PNG/WebP bytes with the pinned actual writer.
    # No staged executable or synthetic derivative substitution is accepted.
    identities = ({role: writer.identity(content) for role, content in execution.actual_derivatives(prepared, index).items()}
                  if production is None else production.derive(prepared,index))
    result = {'status': 'NO_CHANGE'}
    if terminal == 'NO_CHANGE':
        require(not any(r[0]['request_id'] == token for r in history.values()) and identities == old_slots[index-1], 'no-change history or derivative drift')
    else:
        key = (ident, index, identities['print']['sha256'])
        require(key in history and key not in accepted, 'missing or repeated coordinated writer history')
        record, saved_manifest, _ = history[key]
        require(record['request_id'] == token and saved_manifest == manifest and record['identities'] == identities,
                'retained writer identity drift')
        accepted[key] = history[key]
        job = f'{execution.LEDGER}/requests/{token}'
        result = {'status': 'COMMITTED_LOCAL_ONLY', 'catalog_sha256': pub.sha(new_raw)}
        require(raw(files, f'{job}/manifest.json') == manifest_raw and raw(files, f'{job}/old_catalog.json') == old_raw
                and raw(files, f'{job}/catalog.json') == new_raw and raw(files, f'{job}/committed.json') == writer.encoded(result),
                'retained job receipt drift')
    verify_tips(pub.parse_catalog(new_raw), accepted, root=root)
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
    return paths, pub.sha(pub.canonical([checkpoint, token, {
        'terminal_sha256': reservation.digest_record(records[-1]),
        'files': {name: pub.sha(stage(name)) for name in STAGING},
        'history_sha256': history_identity(accepted),
    }]))


def verify_retained(root, files, dirs, all_entries, history, expected_prefix, *, production=None):
    admin_base = execution.ADMIN if production is None else production.admin_base
    require(dirs.get('staging') == dirs.get(admin_base) == 0o700, 'v2 root mode')
    retained = [p for p in dirs if str(Path(p).parent) == execution.RESERVATION]
    require(len(retained) <= writer.MAX_HISTORY_JOBS, 'retained request bound')
    pending = {}
    for chain in retained:
        token = Path(chain).name
        require(writer.matches(writer.REQUEST, token), 'retained token')
        stage = f'staging/{token}'
        plan = writer.decode(private(files, f'{stage}/plan.json'))
        checkpoint = plan.get('prefix_sha256')
        require(writer.matches(writer.HASH, checkpoint) and checkpoint not in pending, 'forked or malformed predecessor')
        pending[checkpoint] = (chain,token)
    paths, accepted, checkpoint = set(), {}, EMPTY_PREFIX
    while pending:
        require(checkpoint in pending, 'missing or cyclic predecessor')
        chain, token = pending.pop(checkpoint)
        verified, checkpoint = verify_request(root, files, dirs, history, accepted, checkpoint, chain, token, production=production)
        require(not paths & verified, 'overlapping request evidence')
        paths |= verified
    require(accepted == history and checkpoint == expected_prefix, 'orphan history or stale trusted checkpoint')
    verify_tips(list(all_entries.values()), history, root=root)
    return paths
