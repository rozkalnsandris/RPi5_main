"""Production ADMIN adapter for the existing v2 coordinator (no standalone CLI)."""
from pathlib import Path
import os
import re
import stat

import coloring_pages_replacement_execution_v2 as execution
import coloring_pages_replacement_retained_v2 as retained
import coloring_pages_replacement_runtime_v2 as runtime
import coloring_pages_replacement_public_probe_v2 as public_probe
from coloring_pages_replacement_execution_v1 import pub, reservation, writer
from coloring_pages_replacement_reservation_v1 import require

ADMIN='state/admin-publish/page-replacements'
SEALED='state/admin-publish/page-replacement-evidence'
LEDGER=execution.LEDGER
RES=execution.RESERVATION
SCHEMA='production-admin-confirmation-v2'
CONTRACT=Path('/usr/local/lib/coloring-pages-replacement/participants-v2.json')
ATTESTATION=Path('/etc/coloring-pages-replacement/participants-v2.json')
# A bounded inventory of replacement-owned evidence, not the entire public corpus.
# Full content inventory belongs to serialized backup, not each request.
MAX_TOTAL=256*1024*1024
MAX_FILES=4096


def verified_inventory(config):
    for path in (CONTRACT,ATTESTATION):
        runtime.safe_dir(path.parent,0)
    contract_raw=runtime.read_fixed(CONTRACT,0,None,0o644,65536)
    attestation_raw=runtime.read_fixed(ATTESTATION,0,None,0o644,65536)
    contract=runtime.canonical_object(contract_raw)
    attestation=runtime.canonical_object(attestation_raw)
    require(pub.sha(contract_raw)==config['participant_contract_sha256']
            and pub.sha(attestation_raw)==config['participant_evidence_sha256'],
            'participant source or owner-reviewed coverage evidence drift')
    require(set(contract)=={'schema','participants'} and contract['schema']=='replacement-participants-v2'
            and set(contract['participants'])==set(reservation.PARTICIPANTS),'participant source coverage')
    require(set(attestation)=={'schema','contract_sha256','scope','scheduler_inventory_sha256',
            'direct_writer_exclusion_sha256','serialized_backup_restore_sha256','participants'}
            and attestation['schema']=='replacement-installed-coverage-v2'
            and attestation['scope']=='ACTUAL_RPI5'
            and attestation['contract_sha256']==pub.sha(contract_raw)
            and all(writer.matches(writer.HASH,attestation[k]) for k in ('scheduler_inventory_sha256',
                 'direct_writer_exclusion_sha256','serialized_backup_restore_sha256'))
            and set(attestation['participants'])==set(reservation.PARTICIPANTS),'installed coverage missing')
    result={}
    for name,status in reservation.PARTICIPANTS.items():
        spec=contract['participants'][name]
        observed=attestation['participants'][name]
        private=runtime.PRIVATE_BACKUP_SOURCES if name=='backup-and-restore' else frozenset()
        observed_keys={'status','source_identity_sha256','exclusion_or_guard_sha256'}
        if private:
            observed_keys.add('private_file_fingerprints')
        require(set(spec)=={'status','installed'} and spec['status']==status
                and type(spec['installed']) is dict
                and set(observed)==observed_keys
                and observed['status']==status
                and writer.matches(writer.HASH,observed['exclusion_or_guard_sha256']),
                'participant source/evidence mismatch')
        if private:
            require(private<=set(spec['installed'])
                    and type(observed['private_file_fingerprints']) is dict
                    and set(observed['private_file_fingerprints'])==private,
                    'private backup source coverage')
        observed_sources={}
        for filename,digest in spec['installed'].items():
            path=Path(filename)
            require(path.is_absolute() and path.is_relative_to('/usr/local')
                    and writer.matches(writer.HASH,digest),'invalid installed source pin')
            if filename in private:
                # The root operator verifies SHA-256 without disclosing the
                # bytes; the reviewed attestation binds the exact fingerprint.
                # Root-only backup invocation also rehashes both sources.
                pin=observed['private_file_fingerprints'][filename]
                require(type(pin) is list and all(type(n) is int for n in pin)
                        and pin==runtime.private_backup_fingerprint(path),
                        'private backup source fingerprint drift')
                observed_sources[filename]=digest
                continue
            runtime.safe_dir(path.parent,0)
            info=path.lstat()
            require(stat.S_IMODE(info.st_mode) in (0o644,0o755),'installed source mode')
            sha=pub.sha(runtime.read_fixed(path,0,None,stat.S_IMODE(info.st_mode),2*1024*1024))
            require(sha==digest,'installed participant source drift')
            observed_sources[filename]=sha
        require(observed['source_identity_sha256']==pub.sha(pub.canonical(observed_sources)),
                'installed participant identity mismatch')
        # The uncoordinated host direct importer must be absent or nonexecutable.
        # Unknown direct/scheduled writers are excluded by the separately
        # reviewed root-owned host inventory (not by fixture evidence).
        if name=='direct-importer-and-other-writers':
            direct=Path('/usr/local/bin/coloring-pages-import')
            if not reservation.missing(direct):
                info=direct.lstat()
                require(direct.resolve(strict=True)==direct and stat.S_ISREG(info.st_mode)
                        and info.st_uid==0 and not stat.S_IMODE(info.st_mode)&0o133,
                        'direct importer not excluded')
        result[name]={'status':status,'evidence_sha256':pub.sha(pub.canonical(
            {'contract':spec,'observed':observed,'coverage_sha256':pub.sha(attestation_raw)}))}
    return result


class ProductionBackend:
    admin_base=SEALED
    schema=SCHEMA
    writer_source=runtime.WRITER_SOURCE

    def __init__(self):
        self.root=runtime.ROOT
        self.lock_path=runtime.LOCK
        self.image=runtime.ImageWorker()
        self.token=None
        self.activity=None
        self.probed=False
        self.inventory()
        runtime.checkpoint_read()

    def inventory(self):
        self.image.check()
        return verified_inventory(self.image.config)

    def executor_digest(self):
        files=[Path(__file__),Path(execution.__file__),Path(retained.__file__),Path(runtime.__file__),
               Path(public_probe.__file__),Path(pub.__file__),Path(reservation.__file__),Path(writer.__file__),
               Path(execution.sitemap.__file__)]
        identities={p.name:pub.sha(runtime.read_fixed(p.resolve(),0,None,0o644,2*1024*1024)) for p in files}
        return 'sha256:'+pub.sha(pub.canonical(dict(identities,worker=self.writer_source)))

    def locked(self):
        return runtime.locked_store(self.image.lock)

    def derive(self,prepared,index):
        return self.image.derive(prepared,index)

    def dispatch(self,binding,plan,prefix):
        self.inventory()
        return self.image.execute(binding,plan,prefix)

    def capture(self,root,entry,urls):
        require(root==self.root,'capture root drift')
        self.inventory()
        return public_probe.capture(root,entry,urls,expected_sha256=self.image.config['browser_sha256'])

    @staticmethod
    def projected_check_admin(token,sealed_terminal,prepared,original):
        def check(t,record,raw):
            # Only this chain is projected terminal; older retained
            # chains are verified against their actual ADMIN receipts.
            if t!=token:
                return original(t,record,raw)
            require(record==sealed_terminal and raw==prepared,
                    'projected ADMIN terminal drift')
        return check

    def check_admin(self,token,record,prepared):
        require(writer.matches(writer.REQUEST,token),'ADMIN token')
        directory=self.root/ADMIN/token
        runtime.safe_dir(directory,os.geteuid(),os.getegid(),0o700)
        actual=pub.read_fixed(self.root,f'{ADMIN}/{token}/request.json',writer.MAX_MANIFEST)
        raw=pub.read_fixed(self.root,f'{ADMIN}/{token}/prepared.png',writer.MAX_FILE)
        require(stat.S_IMODE((directory/'request.json').lstat().st_mode)==0o600
                and stat.S_IMODE((directory/'prepared.png').lstat().st_mode)==0o600
                and writer.decode(actual)==record and raw==prepared,'actual ADMIN confirmation or receipt drift')

    def check_dispatch(self,store,prefix,record,prepared):
        store.ordinary_guard()
        self.inventory()
        require(runtime.checkpoint_read()['prefix_sha256']==prefix,'external checkpoint drift')
        self.check_admin(record['request_id'],record,prepared)

    def finish_admin(self,store,token,record,prepared,terminal):
        store.check()
        self.check_admin(token,record,prepared)
        directory=self.root/ADMIN/token
        next_path=directory/'request.next'
        pub.write_once(next_path,writer.encoded(dict(record,state=terminal)))
        store.check()
        self.check_admin(token,record,prepared)
        os.replace(next_path,directory/'request.json')
        reservation.fsync_dir(directory)
        self.check_admin(token,dict(record,state=terminal),prepared)

    def persist_checkpoint(self,store,previous,terminal,prefix):
        self.inventory()
        old=runtime.checkpoint_read()
        require(old['prefix_sha256']==previous,'stale external checkpoint')
        runtime.checkpoint_advance(store,old,terminal,prefix)

    def scan(self,root):
        require(root==self.root,'production scan root drift')
        files,dirs={},{}
        total=0

        def add(relative,limit=writer.MAX_FILE):
            nonlocal total
            if relative in files:
                return files[relative][1]
            require(len(files)+len(dirs)<MAX_FILES and total<MAX_TOTAL,'replacement evidence inventory bound')
            raw=pub.read_fixed(root,relative,min(limit,MAX_TOTAL-total))
            total+=len(raw)
            files[relative]=(stat.S_IMODE((root/relative).lstat().st_mode),raw)
            return raw

        def walk(relative,depth=0):
            require(depth<=6 and len(files)+len(dirs)<MAX_FILES,'replacement evidence directory bound')
            path=root/relative
            info=runtime.safe_dir(path,os.geteuid(),os.getegid(),0o700)
            dirs[relative]=stat.S_IMODE(info.st_mode)
            with os.scandir(path) as items:
                for item in items:
                    require(re.fullmatch(r'[A-Za-z0-9._-]{1,160}',item.name) is not None,'replacement evidence name')
                    child=relative+'/'+item.name
                    if item.is_dir(follow_symlinks=False):
                        walk(child,depth+1)
                    else:
                        add(child,max(writer.MAX_FILE,pub.MAX_BYTES))
            require(runtime.fingerprint(path.lstat())==runtime.fingerprint(info),'replacement directory drift')

        for path in ('staging',SEALED,LEDGER,RES):
            walk(path)
        catalog=pub.parse_catalog(add('public/catalog.json',writer.MAX_CATALOG))
        add('public/sitemap.xml',pub.MAX_BYTES)
        for name in ('categories','topics'):
            add(f'public/{name}.json',writer.MAX_MANIFEST)
        if self.activity:
            selected=[e for e in catalog if e['id']==self.activity]
            require(len(selected)==1,'current target disappeared')
            for url in pub.slot_paths(selected[0]):
                add('public'+url)
        tokens=[Path(p).name for p in dirs if str(Path(p).parent)=='staging']
        for token in tokens:
            require(writer.matches(writer.REQUEST,token),'sealed stage token')
            stage=f'staging/{token}'
            manifest=writer.decode(files[stage+'/manifest.json'][1])
            writer.validate_request(manifest,token)
            for path in execution.stage_paths(manifest):
                add(path)
            add(f'{ADMIN}/{token}/request.json',writer.MAX_MANIFEST)
            add(f'{ADMIN}/{token}/prepared.png')
            for name in ('old-catalog.json','result-catalog.json'):
                if stage+'/'+name not in files:
                    continue
                entries=pub.parse_catalog(files[stage+'/'+name][1])
                target=[e for e in entries if e['id']==manifest['activity_id']]
                require(len(target)==1,'retained target absent')
                for url in pub.slot_paths(target[0]):
                    add('public'+url)
        return files,dirs

    def validate(self,root,files,dirs,prefix):
        require(root==self.root,'production validation root drift')
        entries=pub.parse_catalog(files['public/catalog.json'][1])
        history=writer.scan_history(root,root/LEDGER,root/LEDGER/'requests')
        tokens={Path(p).name for p in dirs if str(Path(p).parent)==RES}
        require(all(writer.matches(writer.REQUEST,t) for t in tokens)
                and len(tokens)<=writer.MAX_HISTORY_JOBS,'retained chains')
        for base,expected_files in ((RES,{'inventory.json','current.json'}|{f'{i}.json' for i in range(6)}),
                                    ('staging',retained.STAGING),(SEALED,{'request.json','prepared.png'})):
            require({Path(p).name for p in dirs if str(Path(p).parent)==base}==tokens,'retained root coverage')
            expected_dirs={base}|{base+'/'+t for t in tokens}
            require({p for p in dirs if p==base or p.startswith(base+'/')}==expected_dirs,'retained directory coverage')
            require({p for p in files if p.startswith(base+'/')}==
                    {base+'/'+t+'/'+f for t in tokens for f in expected_files},'retained file coverage')
        expected_ledger={f'{LEDGER}/staged/{t}.json' for t in tokens}
        for (activity,index,digest),(record,_,_) in history.items():
            token=record['request_id']
            require(token in tokens,'unbound writer history')
            job=f'{LEDGER}/requests/{token}'
            expected_ledger.add(f'{LEDGER}/{activity}/{index}/{digest}.json')
            expected_ledger|={f'{job}/{name}' for name in ('intent.json','committed.json','manifest.json',
                'catalog.json','old_catalog.json',record['source_filename'])}
            expected_ledger|={f'{job}/{Path(url).name}' for url in record['pointers'].values()}
        require({p for p in files if p.startswith(LEDGER+'/')}==expected_ledger,'writer ledger coverage')
        expected_dirs={LEDGER,f'{LEDGER}/requests',f'{LEDGER}/staged'}
        for path in expected_ledger:
            expected_dirs|={p.as_posix() for p in Path(path).parents if p.as_posix().startswith(LEDGER)}
        require({p for p in dirs if p==LEDGER or p.startswith(LEDGER+'/')}==expected_dirs,'writer ledger directory coverage')
        execution.sitemap.validate_xml(files['public/sitemap.xml'][1],execution.sitemap.expected_previews(entries))
        retained.verify_retained(root,files,dirs,{e['id']:e for e in entries},history,prefix,production=self)
        archives=set()
        if self.activity and not reservation.missing(root/f'state/admin-publish/archive/{self.activity}.json'):
            archives.add(self.activity)
        return entries,archives,history

    def checked_snapshot(self,root,store,prefix):
        store.ordinary_guard()
        require(runtime.checkpoint_read()['prefix_sha256']==prefix,'trusted checkpoint mismatch')
        before=self.scan(root)
        result=self.validate(root,*before,prefix)
        require(self.scan(root)==before,'retained snapshot drift')
        store.ordinary_guard()
        return before,result

    def snapshot_locked(self,entry,index,fd):
        if not self.probed:
            self.image.probe()
            public_probe.check_available(self.image.config['browser_sha256'],
                                         production=self.root==public_probe.PRODUCTION_CONTENT)
            self.probed=True
        # Called inside the ADMIN's existing lock scope; no second flock fd.
        lock=runtime.host_lock()
        info=os.fstat(fd)
        require((info.st_dev,info.st_ino)==(lock['device'],lock['inode']),'ADMIN lock identity')
        self.activity=entry['id']
        store=reservation.LockedStore(self.lock_path,lock['uid'],lock['gid'],fd)
        prefix=runtime.checkpoint_read()['prefix_sha256']
        _,(entries,archives,history)=self.checked_snapshot(self.root,store,prefix)
        require(self.activity not in archives and entry in entries and self.activity not in execution.EXCLUDED
                and type(index) is int and 1<=index<=len(entry['pages']),'ADMIN target ineligible')
        slot=writer.slot_identity(self.root,self.root/LEDGER,self.activity,index,entry['pages'][index-1],
                                  entry['thumb'],history=history)
        return {'old':{k:slot[k] for k in ('master','print','preview')},
                **{name+'_sha256':pub.sha(pub.read_fixed(self.root,'public/'+name+'.json',writer.MAX_MANIFEST))
                   for name in ('categories','topics')}}

    def execute(self,manifest,prepared_path):
        token=manifest['request_id']
        writer.validate_request(manifest,token)
        require(Path(prepared_path)==self.root/ADMIN/token/'prepared.png','ADMIN prepared source path')
        self.token,self.activity=token,manifest['activity_id']
        raw=pub.read_fixed(self.root,f'{ADMIN}/{token}/prepared.png',writer.MAX_FILE)
        require(writer.identity(raw)==manifest['prepared'],'prepared bytes drift')
        prefix=runtime.checkpoint_read()['prefix_sha256']
        self.image.probe()
        public_probe.check_available(self.image.config['browser_sha256'],
                                     production=self.root==public_probe.PRODUCTION_CONTENT)
        terminal,_=execution._execute(self.lock_path,token,self.activity,manifest['page_index'],raw,
                                      prefix,None,None,production=self)
        return terminal

    def recover_published(self,token,fd):
        """Complete a published-but-unreleased replacement chain.

        The executor can die after SITEMAP_READY (catalog and sitemap
        already published) but before PUBLIC_VERIFIED / checkpoint /
        RELEASED.  Archiving the reservation as-is (the old recovery)
        left retained history that validate() rejects forever, blocking
        every later replacement.  Recovery therefore performs the exact
        missing terminal steps instead: rederive the public evidence
        from the staged result catalog, candidate sitemap and retained
        media (the same derivation verify_request independently
        re-checks), validate the projected completed inventory before
        mutating anything, then advance, mark both request copies
        terminal, persist the checkpoint and release.  Nothing is
        deleted; a failure mid-way leaves a chain this same recovery
        can retry.  Also repairs chains already archived incomplete by
        the old rename-only recovery (admin record already terminal).
        Called inside the ADMIN's existing lock scope.
        """
        if not re.fullmatch(r'[0-9a-f]{32}',token):
            raise reservation.Block('recovery token')
        lock=runtime.host_lock()
        info=os.fstat(fd)
        require((info.st_dev,info.st_ino)==(lock['device'],lock['inode']),'ADMIN lock identity')
        root=self.root
        sealed_req=writer.decode(pub.read_fixed(root,f'{SEALED}/{token}/request.json',writer.MAX_MANIFEST))
        require(sealed_req['request_id']==token,'sealed recovery request drift')
        # From here on use only the on-disk sealed identity for paths.
        token=sealed_req['request_id']
        if not re.fullmatch(r'[0-9a-f]{32}',token):
            raise reservation.Block('recovery token')
        self.token,self.activity=token,sealed_req['activity_id']
        active_dir=root/RES/'active'
        archived_dir=root/RES/token
        archived=reservation.missing(active_dir)
        require(archived != reservation.missing(archived_dir),'recovery reservation location')
        chain=f'{RES}/{token}'
        source=f'{RES}/active' if not archived else chain
        files,dirs=self.scan(root)
        current=reservation.decode(files[source+'/current.json'][1])
        phase=current['phase']
        require(phase in ('SITEMAP_READY','PUBLIC_VERIFIED'),'recovery phase not published')
        count=reservation.PHASES.index(phase)+1
        records=[reservation.decode(files[f'{source}/{i}.json'][1]) for i in range(count)]
        binding=records[0]['binding']
        require(binding['request_id']==token and binding['activity_id']==sealed_req['activity_id']
                and binding['page_index']==sealed_req['page_index'],'recovery binding drift')
        for i,record in enumerate(records):
            reservation.validate_record(record,binding,i,records[:i])
        require(records[-1]==current,'recovery pointer drift')
        local=records[2]['evidence']
        terminal='NO_CHANGE' if local['outcome']=='NO_CHANGE' else 'VERIFIED'
        stage=f'staging/{token}'
        old_raw=files[stage+'/old-catalog.json'][1]
        new_raw=files[stage+'/result-catalog.json'][1]
        xml=files[stage+'/candidate.xml'][1]
        old_paths,new_paths,entry=pub.catalog_delta(old_raw,new_raw,binding,local)
        media={u:pub.read_fixed(root,'public'+u,writer.MAX_FILE) for u in old_paths|new_paths}
        orders={'detail':[p['preview'] for p in entry['pages']],
                'print':[p['print'] for p in entry['pages']],
                'zip':[p['print'] for p in entry['pages']]}
        evidence={'request_id':token,'catalog_sha256':pub.sha(new_raw),'sitemap_sha256':pub.sha(xml),
                  'responses':{u:pub.fixture_identity(raw) for u,raw in
                               {'/catalog.json':new_raw,'/sitemap.xml':xml,**media}.items()},
                  'orders':orders}
        public={'catalog_sha256':pub.sha(new_raw),'sitemap_sha256':pub.sha(xml),
                'public_evidence_sha256':pub.sha(pub.canonical(evidence))}
        if phase=='PUBLIC_VERIFIED':
            require(records[3]['evidence']==public,'recovery public evidence drift')
            rec4=records[3]
        else:
            rec4=dict(records[3],phase='PUBLIC_VERIFIED',
                      previous_sha256=reservation.digest_record(records[3]),evidence=public)
            reservation.validate_record(rec4,binding,4,records)
        rec5=dict(rec4,phase='RELEASED',previous_sha256=reservation.digest_record(rec4),
                  evidence={'terminal_evidence_sha256':pub.sha(pub.canonical(public))})
        reservation.validate_record(rec5,binding,5,records if phase=='PUBLIC_VERIFIED' else records+[rec4])
        plan=writer.decode(files[stage+'/plan.json'][1])
        prefix=plan['prefix_sha256']
        require(runtime.checkpoint_read()['prefix_sha256']==prefix,'recovery checkpoint predecessor drift')
        history=writer.scan_history(root,root/LEDGER,root/LEDGER/'requests')
        checkpoint=pub.sha(pub.canonical([prefix,token,{
            'terminal_sha256':reservation.digest_record(rec5),
            'files':{name:pub.sha(files[f'{stage}/{name}'][1]) for name in retained.STAGING},
            'history_sha256':retained.history_identity(history)}]))
        # Projected completed inventory must validate before any mutation.
        projected={p.replace(source+'/',chain+'/',1) if p.startswith(source+'/') else p:v
                   for p,v in files.items()}
        projected_dirs={chain if p==source else p:v for p,v in dirs.items()}
        projected[chain+'/4.json']=(0o600,reservation.encode(rec4))
        projected[chain+'/5.json']=(0o600,reservation.encode(rec5))
        projected[chain+'/current.json']=(0o600,reservation.encode(rec5))
        sealed_terminal=dict(sealed_req,state=terminal)
        projected[f'{SEALED}/{token}/request.json']=(0o600,writer.encoded(sealed_terminal))
        prepared=files[f'{SEALED}/{token}/prepared.png'][1]
        original_check_admin=self.check_admin
        self.check_admin=self.projected_check_admin(
            token,sealed_terminal,prepared,original_check_admin)
        try:
            self.validate(root,projected,projected_dirs,checkpoint)
        finally:
            self.check_admin=original_check_admin
        require(self.scan(root)==(files,dirs),'recovery inventory drift')
        # Mutate: restore the active location if the old recovery had
        # archived the incomplete chain, then run the normal terminal
        # steps.  Every step is retryable by calling this again.
        if archived:
            os.rename(archived_dir,active_dir)
            reservation.fsync_dir(root/RES)
        store=reservation.LockedStore(self.lock_path,lock['uid'],lock['gid'],fd)
        store.check()
        if phase=='SITEMAP_READY':
            store.advance(binding,'SITEMAP_READY','PUBLIC_VERIFIED',public)
        for base in (SEALED,ADMIN):
            directory=root/base/token
            record=writer.decode(pub.read_fixed(root,f'{base}/{token}/request.json',writer.MAX_MANIFEST))
            if record['state']==terminal:
                continue
            require(record['state']=='DISPATCHING','recovery request state drift')
            next_path=directory/'request.next'
            pub.write_once(next_path,writer.encoded(dict(record,state=terminal)))
            store.check()
            os.replace(next_path,directory/'request.json')
            reservation.fsync_dir(directory)
        self.persist_checkpoint(store,prefix,rec5,checkpoint)
        store.release(binding,rec5['evidence'])
        require(runtime.checkpoint_read()['prefix_sha256']==checkpoint,'recovery checkpoint drift')
        final_files,final_dirs=self.scan(root)
        self.validate(root,final_files,final_dirs,checkpoint)
        return terminal
