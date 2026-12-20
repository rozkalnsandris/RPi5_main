"""One composable request on synthetic data; external checkpoint is mandatory."""
import os
import stat
import subprocess
import sys
from pathlib import Path

import coloring_pages_replacement_execution_v1 as v1
import coloring_pages_sitemap_candidate_v1 as sitemap
from coloring_pages_replacement_execution_v1 import pub, reservation, writer, ADMIN, LEDGER, RESERVATION, EXCLUDED, SOURCE_PINS, stage_paths, layout, actual_derivatives
from coloring_pages_replacement_reservation_v1 import require, locked_store, fsync_dir

ACTUAL_BASE = '15e24a632d94d3dce3afe4c1d255dd7a2d26b1eb'
WRITER_SOURCE = 'd4ebd642f291e415db3193fff573736e758995b9ab4ca77162ec5d5281997731'
PINS = {
  "tools/coloring_pages_replacement_writer.py": [
    "efd7fa3fb3f48b26af48394c906c176b8d6dbb864862ef8b3f6d049b799927e4",
    "1bad1db71c066b2d6b87f22ae744ca2b3ee30cb2"
  ],
  "tools/coloring_pages_replacement_dispatch.py": [
    "de9c885a4c9cabb548a4dc1dc3191e3f0decf99eace900ac0b631ae25029c771",
    "ba0bc7c773199a2260870602667f38336f091132"
  ],
  "tools/coloring_pages_replacement_history_v2.py": [
    "c8a62ddcca9d0c599b948c35b8a16c632d25f3a8029393c911cb45b0c65272c0",
    "3a23800659f2ba05075fd6686eaaed59acfb4f5c"
  ],
  "tools/coloring-pages-import": [
    "33c41bb86aa4d0edb55cd2ab872be67d3a3349a8b1b5bc41a9c218a720ca7a80",
    "34cc40fcea90916799ee72b9a572f9d91972a087"
  ],
  "tools/coloring-pages-print-master": [
    "f0f8b307b837eb11ccf116ed4d62ca3230cb98fd27d5b711c1a4a93d7379a064",
    "be96a38611395a55fdd179a0cc074e1895289010"
  ],
  "tools/coloring_pages_categories.py": [
    "7d718d43a7230e74f154f3856a060ad1f26d45f75ae57f0da814fbd666e2552e",
    "e4a92cb3e2e7e2b2c763102449fdfa18f762ff12"
  ],
  "tools/coloring_pages_topics.py": [
    "94ddff2c7b82c460276d14ad27797675d600712e71df53c593142ec934485207",
    "e394ace51b1ea11ea5258e72e0c83543e5c60371"
  ],
  "metadata/categories.json": [
    "4d4a4a748869994d83f7f715f39c72429c969e55091d54b1db6eb742659bf06b",
    "a37d09d980870521371f08d8906c8c383f962daf"
  ],
  "metadata/topics.json": [
    "f9ab0c7064d8404b337b09e9253909924953f6b2ebcb8d2406cc6382d8765770",
    "0314484037f78aacdfa06434c74377fbda2b7798"
  ],
  "requirements-build.txt": [
    "ae3337e5ae362bf1fad83355272ff595b58aae13d7a7ac67617f6f3161fa0c07",
    "c9a490a4b74bdbd26c1f180ff940bc58357e8e22"
  ]
}


def counterpart():
    root = Path(os.environ['REPLACEMENT_V2_COUNTERPART']).resolve(strict=True)
    import hashlib
    for relative, (digest, blob) in PINS.items():
        path = root / relative
        require(path.resolve(strict=True) == path and path.is_file(), 'counterpart source path')
        raw = path.read_bytes()
        require(pub.sha(raw) == digest and hashlib.sha1(b'blob ' + str(len(raw)).encode() + bytes([0]) + raw, usedforsecurity=False).hexdigest() == blob, 'counterpart source drift')
    identities = {Path(p).name: v[0] for p,v in PINS.items() if p.startswith('tools/')}
    for module in (pub, reservation):
        path = Path(module.__file__).resolve()
        identities[path.name] = pub.sha(path.read_bytes())
    require(pub.sha(pub.canonical(identities)) == WRITER_SOURCE, 'v2 aggregate drift')
    return root


def public_mode(path):
    """Make a freshly written public file world-readable (unprivileged nginx must read it)."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fchmod(fd, 0o644)
        os.fsync(fd)
    finally:
        os.close(fd)


def participant_inventory(evidence):
    v1.source_pins()
    counterpart()
    require(type(evidence) is dict and set(evidence) == set(reservation.PARTICIPANTS), 'participant coverage')
    result = {}
    for name, status in reservation.PARTICIPANTS.items():
        expected = {'scope':'SYNTHETIC_ONLY','status':status,'sources':SOURCE_PINS[name],
                    'reachable':status == 'GUARDED','writer_contract_sha256':WRITER_SOURCE}
        require(evidence[name] == expected and type(evidence[name]['reachable']) is bool, 'participant evidence')
        result[name] = {'status': status, 'evidence_sha256': reservation.digest_record(expected)}
    return result


def executor_identity():
    counterpart()
    paths = [Path(__file__), Path(writer.__file__), Path(pub.__file__), Path(reservation.__file__), Path(sitemap.__file__),
             Path(__file__).with_name('coloring_pages_replacement_retained_v2.py'),
             Path(__file__).with_name('coloring_pages_replacement_lifecycle_v2.py')]
    return 'sha256:' + pub.sha(pub.canonical({**{p.name:pub.sha(p.read_bytes()) for p in paths}, 'worker':WRITER_SOURCE}))


def worker(root, binding, plan_digest, expected_prefix):
    # Fresh process avoids importing v1 and v2 worker modules in the same interpreter.
    source = counterpart() / 'tools'
    sys.path.insert(0,str(source))
    import coloring_pages_replacement_dispatch as dispatch
    import PIL
    require(Path(dispatch.__file__).resolve() == source / 'coloring_pages_replacement_dispatch.py'
            and PIL.__version__ == '13.0.0' and dispatch.source_identity(v2=True) == WRITER_SOURCE, 'worker identity')
    dispatch.execute_fixture_v2(root, expected_binding=binding,
        expected_plan_sha256=plan_digest, expected_writer_sha256=WRITER_SOURCE,
        eligible_ids=frozenset({binding['activity_id']}), expected_prefix_sha256=expected_prefix)


def predict(entry, index, prepared, *, identities=None):
    import copy
    updated = copy.deepcopy(entry)
    values = ({role:writer.identity(raw) for role,raw in actual_derivatives(prepared,index).items()}
              if identities is None else identities)
    for role, identity in values.items():
        if role == 'master':
            continue
        stem = role if role == 'thumb' else f'{role}-{index}'
        ext = 'png' if role == 'print' else 'webp'
        url = '/media/{}/{}-{}.{}'.format(entry['id'],stem,identity['sha256'],ext)
        if role != 'thumb':
            updated['pages'][index-1][role] = url
        if index == 1:
            updated[role] = url
    return updated


def execute(lock, token, activity, index, prepared, expected_prefix, evidence, capture):
    return _execute(lock,token,activity,index,prepared,expected_prefix,evidence,capture)


def _execute(lock, token, activity, index, prepared, expected_prefix, evidence, capture, *, production=None):
    """One request, independently verified; capture must observe actual consumers.

    Return new checkpoint only after recorded terminal release and independent
    full verification. Caller persists it in a separate trusted receipt store.
    No retries, cleanup, migration or replay when any step fails.
    """
    from coloring_pages_replacement_lifecycle_v2 import checked_snapshot, validate
    from coloring_pages_replacement_lifecycle_v1 import scan
    from coloring_pages_replacement_retained_v2 import history_identity, verify_tips, STAGING
    if production is None:
        root = layout(lock)
        get_lock = lambda: locked_store(lock,os.geteuid(),os.getegid())
        inventory = participant_inventory(evidence)
        admin_base, confirmation_schema, writer_source = ADMIN, 'fixture-admin-confirmation-v2', WRITER_SOURCE
        executor = executor_identity()
        derive = lambda raw,slot: {k:writer.identity(v) for k,v in actual_derivatives(raw,slot).items()}
    else:
        root = production.root
        require(lock == production.lock_path and evidence is None and capture is None,
                'production input boundary')
        get_lock = production.locked
        inventory = production.inventory()
        admin_base, confirmation_schema, writer_source = production.admin_base,production.schema,production.writer_source
        executor = production.executor_digest()
        derive = production.derive
        scan = production.scan
        validate = production.validate
        checked_snapshot = production.checked_snapshot
        capture = production.capture
    require(writer.matches(writer.REQUEST,token) and writer.matches(writer.ID,activity)
            and writer.matches(writer.HASH,expected_prefix) and activity not in EXCLUDED
            and type(index) is int and 1 <= index <= 12 and type(prepared) is bytes
            and len(prepared) <= writer.MAX_FILE, 'request input shape')
    stage, admin = f'staging/{token}', f'{admin_base}/{token}'
    def read(name):
        return pub.read_fixed(root, f'{stage}/{name}')
    def write(name,raw):
        pub.write_once(root / stage / name,raw)
    with get_lock() as store:
        snapshot,(entries,archives,history) = checked_snapshot(root,store,expected_prefix)
        require(len([d for d in snapshot[1] if str(Path(d).parent) == RESERVATION]) < writer.MAX_HISTORY_JOBS,
                'retained request bound')
        verify_tips(entries,history,root=root)  # worker deliberately refuses archived missing histories
        selected = [e for e in entries if e['id'] == activity]
        require(len(selected)==1 and activity not in archives and index <= len(selected[0].get('pages',[])), 'target ineligible')
        entry=selected[0]
        old_raw = pub.read_fixed(root,'public/catalog.json')
        slots = [writer.slot_identity(root,root/LEDGER,activity,i,p,entry['thumb'],history=history)
                 for i,p in enumerate(entry['pages'],1)]
        registries = {k:pub.read_fixed(root,f'public/{k}.json',writer.MAX_MANIFEST) for k in ('categories','topics')}
        manifest = dict(schema='replace-activity-page-v1',request_id=token,activity_id=activity,page_index=index,
                        catalog_sha256=pub.sha(old_raw),old={k:slots[index-1][k] for k in ('master','print','preview')},
                        prepared=writer.identity(prepared),**{k+'_sha256':pub.sha(v) for k,v in registries.items()})
        writer.validate_request(manifest,token)
        manifest_raw = writer.encoded(manifest)
        staged,inbox = stage_paths(manifest)
        require(all(reservation.missing(root/p) for p in (stage,admin,staged,inbox,LEDGER+'/requests/'+token)), 'request replay')
        binding={k:manifest[k] for k in ('request_id','activity_id','page_index','catalog_sha256')}
        binding.update(manifest_sha256=pub.sha(manifest_raw),prepared_sha256=pub.sha(prepared),prepared_bytes=len(prepared),
                       executor_digest=executor,inventory_sha256=reservation.digest_record(inventory))
        record=dict({k:manifest[k] for k in ('request_id','activity_id','page_index','catalog_sha256')},
                    state='DISPATCHING',old_preview=entry['pages'][index-1]['preview'],manifest=manifest)
        if production is not None:
            production.check_admin(token, record, prepared)
        confirmation=pub.canonical(dict(schema=confirmation_schema,binding=binding,record=record,slots=slots,
                                   history_sha256=history_identity(history),prefix_sha256=expected_prefix,writer_source_sha256=writer_source))
        derived=derive(prepared,index)
        new_entry=entry if derived==slots[index-1] else predict(entry,index,prepared,identities=derived)
        new_raw=old_raw if new_entry==entry else writer.encoded([new_entry if e['id']==activity else e for e in entries])
        generator=Path(sitemap.__file__).with_name('coloring_pages_sitemap_generator_candidate_v1.py')
        generator_raw=generator.read_bytes()
        require(sitemap.generator_blob(generator_raw)==pub.CANDIDATE_GENERATOR_BLOB,'generator pin')
        import tempfile
        with tempfile.TemporaryDirectory(prefix='cp-sitemap-input-') as name:
            target=Path(name)/'catalog.json';target.write_bytes(new_raw)
            xml=sitemap.invoke_generator(generator,target,pub.sha(new_raw))
        prior=pub.read_fixed(root,'public/sitemap.xml')
        sitemap.validate_xml(prior,sitemap.expected_previews(entries))
        plan=dict(request_id=token,manifest_sha256=pub.sha(manifest_raw),confirmation_sha256=pub.sha(confirmation),
                  prefix_sha256=expected_prefix,old_media={u:pub.fixture_identity(pub.read_fixed(root,'public'+u,writer.MAX_FILE)) for u in pub.slot_paths(entry)},
                  prior_sitemap_sha256=pub.sha(prior),candidate_sitemap_sha256=pub.sha(xml),generator_sha256=pub.sha(generator_raw),
                  sitemap_executor_sha256=pub.sha(Path(sitemap.__file__).read_bytes()))
        plan_raw=pub.canonical(plan)
        require(scan(root)==snapshot and len(plan_raw)<=pub.MAX_PLAN,'pre-dispatch drift or plan bound')
        if production is not None:
            production.check_dispatch(store, expected_prefix, record, prepared)
        store.reserve(binding,inventory)
        for path in (stage,admin):
            (root/path).mkdir(mode=0o700);fsync_dir((root/path).parent)
        for path,raw in ((staged,manifest_raw),(inbox,prepared),(f'{admin}/request.json',writer.encoded(record)),(f'{admin}/prepared.png',prepared)):
            pub.write_once(root/path,raw)
        for name,raw in {'manifest.json':manifest_raw,'old-catalog.json':old_raw,'confirmation.json':confirmation,'plan.json':plan_raw,
                         'prior.xml':prior,'candidate.xml':xml,'generator.py':generator_raw,**{k+'.json':v for k,v in registries.items()}}.items():
            write(name,raw)
        store.advance(binding,'RESERVED','DISPATCH_INTENT',{'dispatch_sha256':pub.sha(plan_raw)})
    if production is None:
        args=pub.canonical([str(root),binding,pub.sha(plan_raw),expected_prefix]).decode()
        process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),args])
        require(process.wait(timeout=120)==0,'worker termination not proven')
        pid, transport_result = process.pid, None
    else:
        pid, transport_result = production.dispatch(binding,pub.sha(plan_raw),expected_prefix)
    with get_lock() as store:
        require(store.load()['phase']=='DISPATCH_INTENT' and store.load()['binding']==binding,'active dispatch drift')
        actual=pub.read_fixed(root,'public/catalog.json')
        require(actual==new_raw,'independent expected catalogue mismatch')
        result={'status':'NO_CHANGE'} if new_entry==entry else {'status':'COMMITTED_LOCAL_ONLY','catalog_sha256':pub.sha(actual)}
        require(production is None or transport_result == result, 'worker transport receipt drift')
        result_raw=read('worker-result.json')
        require(result_raw==writer.encoded(result) and read('worker-start.json')==pub.canonical({'binding':binding,'plan_sha256':pub.sha(plan_raw),'prefix_sha256':expected_prefix}), 'worker receipt drift')
        current=writer.scan_history(root,root/LEDGER,root/LEDGER/'requests')
        verify_tips(pub.parse_catalog(actual),current,root=root)
        require(all(current.get(k)==v for k,v in history.items()) and len(current)==len(history)+(new_entry!=entry),'history drift')
        if new_entry!=entry:
            key=next(k for k in current if k not in history)
            require(current[key][0]['request_id']==token and current[key][1]==manifest and current[key][0]['identities']==derived,'committed identity drift')
        termination=pub.canonical(dict(request_id=token,pid=pid,exitcode=0,plan_sha256=pub.sha(plan_raw),receipt_sha256=pub.sha(result_raw)))
        local=dict(outcome='NO_CHANGE' if new_entry==entry else 'COMMITTED',catalog_sha256=pub.sha(actual),writer_receipt_sha256=pub.sha(result_raw),termination_sha256=pub.sha(termination))
        old_paths,new_paths,checked_entry=pub.catalog_delta(old_raw,actual,binding,local)
        media={u:pub.read_fixed(root,'public'+u,writer.MAX_FILE) for u in old_paths|new_paths}
        require(sum(map(len,media.values()))<=pub.MAX_MEDIA_TOTAL and all(pub.fixture_identity(media[u])==plan['old_media'][u] for u in old_paths), 'media retention drift')
        require(all(v is None or pub.sha(media[u])==v for u,v in new_paths.items()),'new media digest drift')
        for name,raw in {'manifest.json':manifest_raw,'old-catalog.json':old_raw,'confirmation.json':confirmation,'plan.json':plan_raw,'prior.xml':prior,'candidate.xml':xml,'generator.py':generator_raw,**{k+'.json':v for k,v in registries.items()}}.items():
            require(read(name)==raw,'staged input drift')
        require(pub.read_fixed(root,'public/sitemap.xml')==prior,'prior sitemap drift')
        require(sitemap.invoke_generator(root/stage/'generator.py',root/'public/catalog.json',pub.sha(actual))==xml,'candidate generation drift')
        write('result-catalog.json',actual);write('termination.json',termination)
        store.advance(binding,'DISPATCH_INTENT','LOCAL_VERIFIED',local)
        store.advance(binding,'LOCAL_VERIFIED','SITEMAP_READY',pub.sitemap_evidence(plan,local))
        write('sitemap-apply-intent.json',pub.sitemap_intent(binding,plan))
        if prior!=xml:
            partial=root/'public/.replacement-sitemap.partial';pub.write_once(partial,xml);public_mode(partial)
            store.check();os.replace(partial,root/'public/sitemap.xml');fsync_dir(partial.parent)
            require(stat.S_IMODE((root/'public/sitemap.xml').lstat().st_mode)==0o644,'public sitemap mode')
        write('sitemap-apply-receipt.json',pub.sitemap_receipt(binding,plan))
        expected={'/catalog.json':actual,'/sitemap.xml':xml,**media}
        orders={'detail':[p['preview'] for p in checked_entry['pages']], 'print':[p['print'] for p in checked_entry['pages']], 'zip':[p['print'] for p in checked_entry['pages']]}
        observed=capture(root,checked_entry,tuple(expected))
        require(observed=={'responses':{u:{'status':200,'body':raw} for u,raw in expected.items()},'orders':orders},'public consumer evidence drift')
        require(all(pub.read_fixed(root,'public'+u)==raw for u,raw in expected.items()),'public bytes changed during capture')
        public={'catalog_sha256':pub.sha(actual),'sitemap_sha256':pub.sha(xml),'public_evidence_sha256':pub.sha(pub.canonical(dict(request_id=token,catalog_sha256=pub.sha(actual),sitemap_sha256=pub.sha(xml),responses={u:pub.fixture_identity(raw) for u,raw in expected.items()},orders=orders)))}
        store.advance(binding,'SITEMAP_READY','PUBLIC_VERIFIED',public)
        terminal='NO_CHANGE' if new_entry==entry else 'VERIFIED'
        admin_path=root/admin/'request.json'; require(admin_path.read_bytes()==writer.encoded(record),'ADMIN drift')
        next_path=root/admin/'request.next';pub.write_once(next_path,writer.encoded(dict(record,state=terminal)))
        store.check();os.replace(next_path,admin_path);fsync_dir(admin_path.parent)
        if production is not None:
            production.finish_admin(store, token, record, prepared, terminal)
        # Independently validate the exact prospective RELEASED inventory before
        # removing the active barrier. No synthesized record is persisted here.
        active=f'{RESERVATION}/active'
        chain=f'{RESERVATION}/{token}'
        terminal_record=dict(store.load(),phase='RELEASED',
            previous_sha256=reservation.digest_record(store.load()),
            evidence={'terminal_evidence_sha256':pub.sha(pub.canonical(public))})
        reservation.validate_record(terminal_record,binding,5,store.history())
        files,dirs=scan(root)
        projected_files={p.replace(active+'/',chain+'/',1) if p.startswith(active+'/') else p:v for p,v in files.items()}
        projected_dirs={chain if p==active else p:v for p,v in dirs.items()}
        projected_files[chain+'/5.json']=(0o600,reservation.encode(terminal_record))
        projected_files[chain+'/current.json']=(0o600,reservation.encode(terminal_record))
        checkpoint=pub.sha(pub.canonical([expected_prefix,token,{
            'terminal_sha256':reservation.digest_record(terminal_record),
            'files':{name:pub.sha(read(name)) for name in STAGING},
            'history_sha256':history_identity(current)}]))
        validate(root,projected_files,projected_dirs,checkpoint)
        require(scan(root)==(files,dirs),'terminal validation inventory drift')
        if production is not None:
            production.persist_checkpoint(store,expected_prefix,terminal_record,checkpoint)
        store.release(binding,terminal_record['evidence'])
        require(scan(root)==(projected_files,projected_dirs),'terminal release identity drift')
        store.ordinary_guard()
        return terminal,checkpoint


if __name__ == '__main__':
    from json import loads
    root,binding,plan,prefix=loads(sys.argv[1])
    worker(Path(root),binding,plan,prefix)
