"""Owner-gated, first-request precommit recovery; no HTTP/installer entrypoint.

Use the still-installed reviewed runtime to prove the old dispatch. The caller
must separately provision a root-controlled, exact-source operator invocation.
Never start a worker, retry a request, advance a checkpoint or publish media.
"""
from pathlib import Path
import os

import coloring_pages_replacement_backup_v2 as backup
import coloring_pages_replacement_coordinator_v2 as coordinator
import coloring_pages_replacement_runtime_v2 as runtime
from coloring_pages_replacement_execution_v1 import pub, reservation, writer, stage_paths
from coloring_pages_replacement_execution_v2 import sitemap

require = reservation.require
STAGE = {'manifest.json','old-catalog.json','confirmation.json','plan.json',
         'prior.xml','candidate.xml','generator.py','categories.json','topics.json'}
EMPTY = {'schema':runtime.CHECKPOINT_SCHEMA,'prefix_sha256':runtime.EMPTY_PREFIX,
         'request_id':None,'terminal_sha256':None}
PRODUCTION = Path('/srv/coloring-pages-content')


def exact_directory(path, names, store):
    reservation.identity(path,store.uid,store.gid,0o700,True)
    require(path.resolve(strict=True)==path and {p.name for p in path.iterdir()}==names,
            'precommit directory coverage')


def inspect(root, store, token, *, checkpoint, inventory, executor, source):
    """Side-effect-free proof under the existing exclusive publication lock."""
    store.check()
    require(writer.matches(writer.REQUEST,token) and writer.matches(writer.HASH,source)
            and checkpoint==EMPTY and store.path==root/'state/drive-ingest/.lock',
            'precommit recovery scope/checkpoint')
    current=store.load()
    binding=current['binding']
    require(current['phase']=='DISPATCH_INTENT' and binding['request_id']==token
            and binding['executor_digest']==executor
            and binding['inventory_sha256']==reservation.digest_record(inventory),
            'precommit binding/participant drift')
    stage='staging/'+token
    sealed=coordinator.SEALED+'/'+token
    admin=coordinator.ADMIN+'/'+token
    ledger=coordinator.LEDGER
    res=coordinator.RES
    for relative,names in ((res,{'active'}),(res+'/active',{'current.json','inventory.json','0.json','1.json'}),
            ('staging',{token}),(stage,STAGE),(coordinator.SEALED,{token}),
            (sealed,{'request.json','prepared.png'}),(admin,{'request.json','prepared.png','upload.png'}),
            (ledger,{'staged','requests'}),(ledger+'/requests',set()),(ledger+'/staged',{token+'.json'})):
        exact_directory(root/relative,names,store)
    files={}
    def read(relative,limit=writer.MAX_FILE,private=False):
        if private:
            reservation.identity(root/relative,store.uid,store.gid,0o600)
        raw=pub.read_fixed(root,relative,limit)
        files[relative]=pub.sha(raw)
        return raw
    for name in ('current.json','inventory.json','0.json','1.json'):
        read(res+'/active/'+name,reservation.MAX_RECORD,True)
    manifest_raw=read(stage+'/manifest.json',writer.MAX_MANIFEST,True)
    manifest=writer.decode(manifest_raw)
    writer.validate_request(manifest,token)
    require(pub.sha(manifest_raw)==binding['manifest_sha256']
            and all(manifest[k]==binding[k] for k in ('request_id','activity_id','page_index','catalog_sha256'))
            and manifest['prepared']=={'sha256':binding['prepared_sha256'],'size_bytes':binding['prepared_bytes']},
            'manifest binding')
    staged,inbox=stage_paths(manifest)
    require(read(staged,writer.MAX_MANIFEST,True)==manifest_raw,'staged manifest drift')
    read(admin+'/upload.png',private=True)  # preserve and fingerprint the original upload
    prepared=read(inbox,private=True)
    require(writer.identity(prepared)==manifest['prepared']
            and read(admin+'/prepared.png',private=True)==prepared
            and read(sealed+'/prepared.png',private=True)==prepared,'prepared identity drift')
    old=read(stage+'/old-catalog.json',writer.MAX_CATALOG,True)
    require(read('public/catalog.json',writer.MAX_CATALOG)==old
            and pub.sha(old)==binding['catalog_sha256'],'catalogue already changed')
    entries=pub.parse_catalog(old)
    selected=[e for e in entries if e['id']==binding['activity_id']]
    require(len(selected)==1 and 2<=len(selected[0].get('pages',[]))<=12
            and binding['page_index']<=len(selected[0]['pages']),'target missing')
    entry=selected[0]
    slots=[writer.slot_identity(root,root/ledger,entry['id'],i,page,entry['thumb'],history={})
           for i,page in enumerate(entry['pages'],1)]
    index=binding['page_index']
    require(manifest['old']=={k:slots[index-1][k] for k in ('master','print','preview')},
            'old target identity drift')
    record=dict({k:manifest[k] for k in ('request_id','activity_id','page_index','catalog_sha256')},
                state='DISPATCHING',old_preview=entry['pages'][index-1]['preview'],manifest=manifest)
    admin_raw=read(admin+'/request.json',writer.MAX_MANIFEST,True)
    require(writer.decode(admin_raw)==record
            and read(sealed+'/request.json',writer.MAX_MANIFEST,True)==writer.encoded(record),
            'ADMIN dispatch identity drift')
    confirmation=read(stage+'/confirmation.json',pub.MAX_PLAN,True)
    require(confirmation==pub.canonical(dict(schema=coordinator.SCHEMA,binding=binding,record=record,
                slots=slots,history_sha256=pub.sha(pub.canonical([])),prefix_sha256=runtime.EMPTY_PREFIX,
                writer_source_sha256=source)),'sealed confirmation drift')
    for name in ('categories','topics'):
        raw=read(stage+'/'+name+'.json',writer.MAX_MANIFEST,True)
        require(pub.sha(raw)==manifest[name+'_sha256']
                and read('public/'+name+'.json',writer.MAX_MANIFEST)==raw,'registry drift')
    plan_raw=read(stage+'/plan.json',pub.MAX_PLAN,True)
    plan=writer.decode(plan_raw)
    require(plan_raw==pub.canonical(plan) and set(plan)==pub.PLAN_KEYS|{'confirmation_sha256','prefix_sha256'}
            and plan['request_id']==token and plan['manifest_sha256']==pub.sha(manifest_raw)
            and plan['confirmation_sha256']==pub.sha(confirmation)
            and plan['prefix_sha256']==runtime.EMPTY_PREFIX
            and current['evidence']=={'dispatch_sha256':pub.sha(plan_raw)},'dispatch plan drift')
    require(plan['old_media']=={url:pub.fixture_identity(read('public'+url))
                                 for url in pub.slot_paths(entry)},'retained media drift')
    prior=read(stage+'/prior.xml',pub.MAX_BYTES,True)
    require(read('public/sitemap.xml',pub.MAX_BYTES)==prior and pub.sha(prior)==plan['prior_sitemap_sha256']
            and reservation.missing(root/'public/.replacement-sitemap.partial'),'sitemap drift')
    sitemap.validate_xml(prior,sitemap.expected_previews(entries))
    candidate=read(stage+'/candidate.xml',pub.MAX_BYTES,True)
    generator=read(stage+'/generator.py',writer.MAX_FILE,True)
    require(pub.sha(candidate)==plan['candidate_sitemap_sha256']
            and pub.sha(generator)==plan['generator_sha256']
            and sitemap.generator_blob(generator)==pub.CANDIDATE_GENERATOR_BLOB
            and pub.sha(Path(sitemap.__file__).read_bytes())==plan['sitemap_executor_sha256'],
            'sitemap plan identity drift')
    # No worker-start/result, intent/commit, additional request or partial
    # transition can exist in the exact checked directory sets above.
    store.check()
    lock=os.fstat(store.fd)
    return {'schema':'precommit-dispatch-recovery-v2','binding':binding,'checkpoint':checkpoint,
            'lock':{'device':lock.st_dev,'inode':lock.st_ino,'uid':store.uid,'gid':store.gid},
            'source_sha256':source,'files':files}


def digest(proof):
    return pub.sha(pub.canonical(proof))


def _archive(root,store,token,proof,expected_sha256,*,inspect_again,quiescent):
    """Preserve every source byte; release the existing barrier last."""
    require(writer.matches(writer.HASH,expected_sha256) and digest(proof)==expected_sha256,
            'owner-approved evidence digest mismatch')
    quiescent()
    require(inspect_again()==proof,'precommit proof drift')
    admin=root/coordinator.ADMIN/token
    manifest=writer.decode(pub.read_fixed(root,'staging/'+token+'/manifest.json',writer.MAX_MANIFEST))
    staged,inbox=stage_paths(manifest)
    archive=admin/'aborted-dispatch'
    require(reservation.missing(archive) and reservation.missing(admin/'request.next'),'recovery already attempted')
    store.check()
    archive.mkdir(mode=0o700)
    reservation.fsync_dir(admin)
    raw=pub.read_fixed(root,coordinator.ADMIN+'/'+token+'/request.json',writer.MAX_MANIFEST)
    require(pub.sha(raw)==proof['files'][coordinator.ADMIN+'/'+token+'/request.json'],'ADMIN changed')
    pub.write_once(archive/'admin-dispatch.json',raw)
    pub.write_once(archive/'receipt.json',pub.canonical(proof))
    def move(source,destination):
        store.check()
        require(reservation.missing(destination) and source.lstat().st_dev==archive.lstat().st_dev,
                'evidence archive collision/filesystem')
        os.rename(source,destination)
        reservation.fsync_dir(source.parent)
        reservation.fsync_dir(destination.parent)
    for source,name in ((root/'staging'/token,'stage'),(root/coordinator.SEALED/token,'sealed'),
                        (root/staged,'manifest.json'),(root/inbox,'inbox.png')):
        move(source,archive/name)
    # Verify archived evidence before changing the administrative receipt.
    for original,expected in proof['files'].items():
        replacements={f'staging/{token}/':archive/'stage',f'{coordinator.SEALED}/{token}/':archive/'sealed'}
        path=root/original
        for prefix,directory in replacements.items():
            if original.startswith(prefix):
                path=directory/original[len(prefix):]
        if original==staged: path=archive/'manifest.json'
        if original==inbox: path=archive/'inbox.png'
        require(pub.sha(pub.read_fixed(root,str(path.relative_to(root)),pub.MAX_BYTES))==expected,
                'preserved evidence drift')
    quiescent()
    require(runtime.checkpoint_read()==proof['checkpoint'],'checkpoint changed')
    cancelled=writer.encoded(dict(writer.decode(raw),state='CANCELLED'))
    pub.write_once(admin/'request.next',cancelled)
    store.check()
    os.replace(admin/'request.next',admin/'request.json')
    reservation.fsync_dir(admin)
    require(pub.read_fixed(root,coordinator.ADMIN+'/'+token+'/request.json',writer.MAX_MANIFEST)==cancelled,
            'terminal ADMIN receipt drift')
    quiescent()
    # The only operation that releases the barrier; no normal RELEASED chain
    # or success checkpoint is fabricated. A prior failure leaves it active.
    move(store.active,archive/'reservation')
    store.active_inode=None
    store.ordinary_guard()
    return expected_sha256


def recover_fixture(root,store,token,expected_sha256,*,inventory,executor,source):
    require(pub.fixture_root_for_lock(store.path)==root,'fixture only')
    def scan():
        return inspect(root,store,token,checkpoint=runtime.checkpoint_read(),
                       inventory=inventory,executor=executor,source=source)
    return _archive(root,store,token,scan(),expected_sha256,inspect_again=scan,quiescent=lambda:None)


def production(token,maintenance_fd,backup_fd,*,expected_sha256=None):
    """Separately authorized operator only, imported with the OLD installed libs.

    None performs read-only proof. Apply requires the exact proof SHA and the
    same root-owned locks, disabled/stopped ADMIN and absent worker. The
    operator must launch as the publication user with inherited held FDs.
    """
    require(runtime.ROOT==PRODUCTION and os.geteuid()!=0 and writer.matches(writer.REQUEST,token),
            'production recovery scope')
    backend=coordinator.ProductionBackend()
    def quiescent():
        backup.prove_held(maintenance_fd,backup.MAINTENANCE)
        backup.prove_held(backup_fd,backup.BACKUP)
        _,raw=runtime.invoke(['/usr/bin/systemctl','show','coloring-pages-admin-publish.service',
            '--property=ActiveState,SubState,MainPID,ControlPID,UnitFileState'],timeout=20)
        pairs=dict(line.split('=',1) for line in raw.decode('ascii').splitlines())
        require(pairs.get('UnitFileState') in ('masked','masked-runtime')
                and pairs.get('ActiveState')=='inactive' and pairs.get('SubState')=='dead'
                and pairs.get('MainPID')==pairs.get('ControlPID')=='0','ADMIN not fenced')
        _,raw=runtime.invoke([runtime.DOCKER,'ps','-a','--filter',
            'name=^/cp-replacement-'+token+'$','--format','{{.ID}}'],timeout=20)
        require(raw==b'','worker termination unresolved')
        backend.inventory()
    quiescent()
    with backend.locked() as store:
        def scan():
            quiescent()
            return inspect(PRODUCTION,store,token,checkpoint=runtime.checkpoint_read(),
                           inventory=backend.inventory(),executor=backend.executor_digest(),
                           source=backend.writer_source)
        proof=scan()
        if expected_sha256 is None:
            return digest(proof)
        return _archive(PRODUCTION,store,token,proof,expected_sha256,inspect_again=scan,quiescent=quiescent)
