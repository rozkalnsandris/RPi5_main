#!/usr/bin/env python3
"""Existing encrypted backup payload hook; independent offline restore verification.

Only the serialized root backup core may stage production content. The verify
entry point reads an extracted offline payload; it never restores live files.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

import coloring_pages_replacement_reservation_v1 as reservation
import coloring_pages_replacement_history_candidate_v1 as writer
import coloring_pages_replacement_publication_v1 as pub
import coloring_pages_replacement_runtime_v2 as runtime
from coloring_pages_replacement_retained_v2 import STAGING,history_identity,verify_tips,EMPTY_PREFIX

ROOT=Path('/srv/coloring-pages-content')
CHECKPOINT=Path('/var/lib/coloring-pages-replacement/checkpoint.json')
MAINTENANCE=Path('/run/lock/rpi5-maintenance-exclusive.lock')
BACKUP=Path('/run/lock/rpi5-backup.lock')
LOCK=ROOT/'state/drive-ingest/.lock'
META='backup-metadata/coloring-pages-replacement-v2.json'
SCHEMA='coloring-pages-backup-inventory-v2'
CONTRACT=Path('/usr/local/lib/coloring-pages-replacement/participants-v2.json')
MAX_ENTRIES=250_000
MAX_TOTAL=128*1024**3
MAX_FILE=1024**3
MAX_MANIFEST=96*1024**2
require=reservation.require


def verify_sources():
    """Root-only hash/fingerprint evidence (no private source bytes leave root)."""
    require(os.geteuid()==0,'backup source verification requires root')
    config=runtime.runtime_config()
    runtime.safe_dir(CONTRACT.parent,0)
    raw=runtime.read_fixed(CONTRACT,0,None,0o644,65536)
    require(pub.sha(raw)==config['participant_contract_sha256'], 'backup contract pin drift')
    contract=runtime.canonical_object(raw)
    require(contract['schema']=='replacement-participants-v2','backup contract schema')
    pins=contract['participants']['backup-and-restore']['installed']
    result={}
    for filename in sorted(runtime.PRIVATE_BACKUP_SOURCES):
        path=Path(filename)
        expected=pins[filename]
        require(writer.matches(writer.HASH,expected),'unmaterialized backup core pin')
        before=runtime.private_backup_fingerprint(path)
        actual=pub.sha(runtime.read_fixed(path,0,0,0o750,2*1024*1024))
        require(actual==expected and before==runtime.private_backup_fingerprint(path),
                'private backup source identity drift')
        result[filename]={'sha256':actual,'fingerprint':before}
    return result


def fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,
            info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def digest_file(path,info):
    h=hashlib.sha256()
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as stream:
        require(fingerprint(os.fstat(stream.fileno()))==fingerprint(info),'backup file identity')
        remaining=info.st_size
        while remaining:
            raw=stream.read(min(1024*1024,remaining))
            require(bool(raw),'backup file truncated')
            h.update(raw);remaining-=len(raw)
        require(not stream.read(1) and fingerprint(os.fstat(stream.fileno()))==fingerprint(info),'backup file drift')
    return h.hexdigest()


def admin_link_role(relative):
    # Existing ADMIN hardlink_to_inbox() retains the prepared job master.
    # No replacement-owned file, arbitrary same-inode alias or other path is
    # admitted by this exception.
    if re.fullmatch(r'inbox/[0-9]{7}(?:-(?:[1-9]|1[0-2]))?\.png',relative):
        return 'inbox'
    if re.fullmatch(r'state/admin-publish/jobs/[0-9a-f]{32}/prepared/page-(?:00[1-9]|01[0-9]|020)\.png',relative):
        return 'prepared'
    return None


def inventory(root, *, admin_links=False):
    """Streaming exact bytes, modes, owners, xattrs and bounded ADMIN links."""
    result={}
    links={}
    total=0
    device=root.lstat().st_dev
    def visit(path):
        nonlocal total
        require(len(result)<MAX_ENTRIES and path.resolve(strict=True)==path,'backup inventory bound/path')
        info=path.lstat()
        relative=path.relative_to(root).as_posix()
        require(info.st_dev==device and len(Path(relative).parts)<=32,'backup cross-device/depth')
        xattrs={name:pub.sha(os.getxattr(path,name,follow_symlinks=False))
                for name in sorted(os.listxattr(path,follow_symlinks=False))}
        value={'mode':stat.S_IMODE(info.st_mode),'uid':info.st_uid,'gid':info.st_gid,'xattrs':xattrs}
        if stat.S_ISDIR(info.st_mode):
            value['type']='directory';result[relative]=value
            with os.scandir(path) as items:
                for item in items:
                    visit(path/item.name)
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_size<=MAX_FILE,
                    'backup nonregular or oversized content')
            if info.st_nlink!=1:
                require(admin_links and info.st_nlink==2 and admin_link_role(relative) is not None
                        and stat.S_IMODE(info.st_mode)==0o600,'backup unsupported hardlink')
                group=links.setdefault((info.st_dev,info.st_ino),[])
                require(len(group)<2,'backup hardlink membership bound')
                group.append((relative,fingerprint(info)))
            total+=info.st_size
            require(total<=MAX_TOTAL,'backup byte bound')
            value.update(type='file',bytes=info.st_size,sha256=digest_file(path,info))
            result[relative]=value
        require(fingerprint(path.lstat())==fingerprint(info),'backup inventory changed')
    visit(root)
    if links:
        lock=root/'state/drive-ingest/.lock'
        owner=lock.lstat()
        require(lock.resolve(strict=True)==lock and stat.S_ISREG(owner.st_mode)
                and owner.st_dev==device and owner.st_nlink==1 and owner.st_size==0
                and stat.S_IMODE(owner.st_mode)==0o600 and owner.st_uid>0 and owner.st_gid>0,
                'backup hardlink operator identity')
        for group in links.values():
            require(len(group)==2,'backup incomplete or external hardlink group')
            (left,a),(right,b)=group
            require({admin_link_role(left),admin_link_role(right)}=={'inbox','prepared'}
                    and a==b and a[3:5]==(owner.st_uid,owner.st_gid)
                    and result[left]==result[right],'backup hardlink pair identity')
            for path,prior in group:
                current=root/path
                require(current.resolve(strict=True)==current
                        and fingerprint(current.lstat())==prior,'backup hardlink pair drift')
            # Relative peer paths survive rsync/tar/extraction; inode numbers
            # are deliberately not persisted across filesystems. Comparing the
            # manifest will reject separated or re-paired equal-byte files.
            result[left]['hardlink_peer']=right
            result[right]['hardlink_peer']=left
        require(fingerprint(lock.lstat())==fingerprint(owner),'backup hardlink operator drift')
    return result


def descriptor_has_write_flock(fd,info):
    # flock belongs to the open file description, not the PID that acquired
    # it. The external flock(1) invoked by the wrapper/core can already have
    # exited when this inherited descriptor is inspected. fdinfo is scoped
    # to this exact description; a different open of the same inode is not.
    expected=(os.major(info.st_dev),os.minor(info.st_dev),info.st_ino)
    matches=0
    for line in Path(f'/proc/self/fdinfo/{fd}').read_text().splitlines():
        p=line.split()
        if (len(p)!=9 or p[0]!='lock:' or p[2:5]!=['FLOCK','ADVISORY','WRITE']
                or p[7:9]!=['0','EOF']):
            continue
        major,minor,inode=p[6].split(':')
        if (int(major,16),int(minor,16),int(inode))==expected:
            matches+=1
    return matches==1


def prove_held(fd,path):
    info=path.lstat()
    require(path.resolve(strict=True)==path and stat.S_ISREG(info.st_mode) and info.st_uid==0
            and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600
            and info.st_size==0 and fingerprint(info)==fingerprint(os.fstat(fd)),
            'serialized backup lock identity')
    require(descriptor_has_write_flock(fd,info),'serialized backup lock not proven held')
    require(path.resolve(strict=True)==path and fingerprint(path.lstat())==fingerprint(info)
            and fingerprint(os.fstat(fd))==fingerprint(info),'serialized backup lock identity')


def checkpoint_prefix(root,checkpoint):
    """Independently join terminal chains to the trusted checkpoint, no writer execution."""
    value=writer.decode(writer.read_bytes(checkpoint,16384))
    require(type(value) is dict and set(value)=={'schema','prefix_sha256','request_id','terminal_sha256'}
            and value['schema']=='rozkalns.rpi5-main.coloring-pages-replacement-checkpoint.v2'
            and writer.matches(writer.HASH,value['prefix_sha256']),'backup checkpoint shape')
    res=root/'state/drive-ingest'/reservation.ROOT_NAME
    require(res.is_dir() and reservation.missing(res/'active'),'backup blocked by unresolved reservation')
    tokens={p.name for p in res.iterdir()}
    require(len(tokens)<=writer.MAX_HISTORY_JOBS and all(writer.matches(writer.REQUEST,t) for t in tokens),
            'backup retained token coverage')
    for base in (root/'staging',root/'state/admin-publish/page-replacement-evidence'):
        require({p.name for p in base.iterdir()}==tokens,'backup retained staging coverage')
    ledger=root/'state/activity-page-replacement'
    history=writer.scan_history(root,ledger,ledger/'requests')
    verify_tips(pub.parse_catalog(writer.read_bytes(root/'public/catalog.json',writer.MAX_CATALOG)),history,root=root)
    pending={}
    for token in tokens:
        chain=res/token
        require({p.name for p in chain.iterdir()}=={'current.json','inventory.json'}|{f'{i}.json' for i in range(6)},
                'backup chain coverage')
        records=[reservation.decode(writer.read_bytes(chain/f'{i}.json',reservation.MAX_RECORD)) for i in range(6)]
        binding=records[0]['binding']
        require(binding['request_id']==token,'backup chain binding')
        for i,record in enumerate(records):
            reservation.validate_record(record,binding,i,records[:i])
        require(reservation.decode(writer.read_bytes(chain/'current.json',reservation.MAX_RECORD))==records[-1],
                'backup terminal pointer drift')
        reservation.validate_inventory(reservation.decode(writer.read_bytes(chain/'inventory.json',reservation.MAX_RECORD)),binding['inventory_sha256'])
        stage=root/'staging'/token
        require({p.name for p in stage.iterdir()}==set(STAGING),'backup stage coverage')
        plan=writer.decode(writer.read_bytes(stage/'plan.json',pub.MAX_PLAN))
        prefix=plan['prefix_sha256']
        require(writer.matches(writer.HASH,prefix) and prefix not in pending,'backup forked predecessor')
        confirmation=writer.decode(writer.read_bytes(stage/'confirmation.json',pub.MAX_PLAN))
        manifest_raw=writer.read_bytes(stage/'manifest.json',writer.MAX_MANIFEST)
        manifest=writer.decode(manifest_raw)
        writer.validate_request(manifest,token)
        require(confirmation['schema']=='production-admin-confirmation-v2'
                and confirmation['binding']==binding and confirmation['record']['manifest']==manifest
                and pub.sha(manifest_raw)==binding['manifest_sha256']
                and pub.sha(writer.read_bytes(stage/'confirmation.json',pub.MAX_PLAN))==plan['confirmation_sha256'],
                'backup sealed confirmation drift')
        terminal='NO_CHANGE' if records[2]['evidence']['outcome']=='NO_CHANGE' else 'VERIFIED'
        record=dict(confirmation['record'],state=terminal)
        for base in ('state/admin-publish/page-replacements','state/admin-publish/page-replacement-evidence'):
            folder=root/base/token
            require(writer.decode(writer.read_bytes(folder/'request.json',writer.MAX_MANIFEST))==record
                    and writer.identity(writer.read_bytes(folder/'prepared.png'))==manifest['prepared'],
                    'backup ADMIN receipt or prepared drift')
        staged=ledger/'staged'/f'{token}.json'
        inbox=root/'inbox'/f"replacement-{token}-{manifest['activity_id']}-{manifest['page_index']}.png"
        require(writer.read_bytes(staged,writer.MAX_MANIFEST)==manifest_raw
                and writer.identity(writer.read_bytes(inbox))==manifest['prepared'],'backup staged input drift')
        pending[prefix]=(token,records[-1],stage)
    prefix=EMPTY_PREFIX
    accepted={}
    terminal_sha=None
    last=None
    while pending:
        require(prefix in pending,'backup missing predecessor')
        last,terminal,stage=pending.pop(prefix)
        for key,item in history.items():
            if item[0]['request_id']==last:
                require(key not in accepted,'backup repeated history')
                accepted[key]=item
        terminal_sha=reservation.digest_record(terminal)
        files={name:pub.sha(writer.read_bytes(stage/name,max(writer.MAX_FILE,pub.MAX_BYTES))) for name in STAGING}
        prefix=pub.sha(pub.canonical([prefix,last,{'terminal_sha256':terminal_sha,'files':files,
                                                 'history_sha256':history_identity(accepted)}]))
    require(accepted==history and value['prefix_sha256']==prefix and value['request_id']==last
            and value['terminal_sha256']==terminal_sha,'backup external checkpoint drift')
    return prefix


def copy_payload(source,checkpoint,payload):
    # Caller holds publication lock. Existing encrypted backup owns the
    # temporary payload. Source and staged copies must agree independently.
    before=inventory(source,admin_links=True)
    cp_before=inventory(checkpoint)
    prefix=checkpoint_prefix(source,checkpoint)
    require(source==ROOT and checkpoint==CHECKPOINT,'production backup source boundary')
    subprocess.run(['/usr/bin/rsync','-aHAXR','--numeric-ids','--',str(source),str(checkpoint),
                    str(payload)+'/'],check=True,timeout=3600,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    staged=payload/source.relative_to('/')
    saved=payload/checkpoint.relative_to('/')
    require(inventory(source,admin_links=True)==before and inventory(checkpoint)==cp_before
            and inventory(staged,admin_links=True)==before and inventory(saved)==cp_before
            and checkpoint_prefix(staged,saved)==prefix,'backup stage/source drift')
    metadata=payload/META
    metadata.parent.mkdir(mode=0o700,exist_ok=True)
    raw=writer.encoded({'schema':SCHEMA,'prefix_sha256':prefix,'content':before,'checkpoint':cp_before})
    require(len(raw)<=MAX_MANIFEST,'backup manifest bound')
    pub.write_once(metadata,raw)


def stage(payload):
    require(os.geteuid()==0 and payload.is_absolute() and payload.resolve(strict=True)==payload
            and payload.name=='payload' and payload.parent.name.startswith('.staging-v12.')
            and payload.lstat().st_uid==0 and not stat.S_IMODE(payload.lstat().st_mode)&0o077,
            'serialized backup staging boundary')
    maintenance_fd=int(os.environ['RPI5_MAINTENANCE_LOCK_FD'])
    backup_fd=9
    prove_held(maintenance_fd,MAINTENANCE)
    prove_held(backup_fd,BACKUP)
    lock=LOCK.lstat()
    require(LOCK.resolve(strict=True)==LOCK and stat.S_ISREG(lock.st_mode) and lock.st_uid>0
            and lock.st_nlink==1 and lock.st_size==0 and stat.S_IMODE(lock.st_mode)==0o600,
            'backup publication lock identity')
    fd=os.open(LOCK,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        require(reservation.inode(os.fstat(fd))==reservation.inode(lock),'publication lock inode drift')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prove_held(maintenance_fd,MAINTENANCE);prove_held(backup_fd,BACKUP)
        require(reservation.inode(LOCK.lstat())==reservation.inode(lock),'publication lock path drift')
        require(reservation.missing(LOCK.parent/reservation.ROOT_NAME/'active'),'replacement reservation blocks backup')
        checkpoint_info=CHECKPOINT.lstat()
        checkpoint_dir=CHECKPOINT.parent.lstat()
        require(CHECKPOINT.resolve(strict=True)==CHECKPOINT and stat.S_ISREG(checkpoint_info.st_mode)
                and checkpoint_info.st_nlink==1 and stat.S_IMODE(checkpoint_info.st_mode)==0o600
                and stat.S_ISDIR(checkpoint_dir.st_mode) and stat.S_IMODE(checkpoint_dir.st_mode)==0o700
                and (checkpoint_info.st_uid,checkpoint_info.st_gid)==(lock.st_uid,lock.st_gid)
                and (checkpoint_dir.st_uid,checkpoint_dir.st_gid)==(lock.st_uid,lock.st_gid)
                and reservation.missing(CHECKPOINT.parent/'checkpoint.next'), 'backup checkpoint identity')
        copy_payload(ROOT,CHECKPOINT,payload)
        require(reservation.inode(LOCK.lstat())==reservation.inode(lock)
                and reservation.missing(LOCK.parent/reservation.ROOT_NAME/'active'),'backup guard drift')
        prove_held(maintenance_fd,MAINTENANCE);prove_held(backup_fd,BACKUP)
    finally:
        os.close(fd)


def verify_restored(payload):
    require(payload.is_absolute() and payload.resolve(strict=True)==payload and payload!=Path('/')
            and not payload.is_relative_to(ROOT) and not ROOT.is_relative_to(payload)
            and not payload.is_relative_to(CHECKPOINT.parent),'offline restore only')
    metadata=payload/META
    require(metadata.resolve(strict=True)==metadata and stat.S_IMODE(metadata.lstat().st_mode)==0o600,
            'restore manifest identity')
    value=writer.decode(writer.read_bytes(metadata,MAX_MANIFEST))
    require(type(value) is dict and set(value)=={'schema','prefix_sha256','content','checkpoint'}
            and value['schema']==SCHEMA,'restore manifest shape')
    root=payload/ROOT.relative_to('/')
    checkpoint=payload/CHECKPOINT.relative_to('/')
    require(inventory(root,admin_links=True)==value['content'] and inventory(checkpoint)==value['checkpoint']
            and checkpoint_prefix(root,checkpoint)==value['prefix_sha256'],'independent restored inventory mismatch')
    return True


if __name__=='__main__':
    try:
        if sys.argv[1:]==['verify-sources']:
            print(pub.canonical(verify_sources()).decode('utf-8'))
            sys.exit(0)
        require(len(sys.argv)==3,'backup hook arguments')
        if sys.argv[1]=='stage':
            stage(Path(sys.argv[2]))
        elif sys.argv[1]=='verify-restored':
            verify_restored(Path(sys.argv[2]))
        else:
            require(False,'backup hook operation')
        print('COLORING_PAGES_BACKUP=PASS')
    except (OSError,ValueError,TypeError,RuntimeError,KeyError,subprocess.SubprocessError):
        print('COLORING_PAGES_BACKUP=BLOCKED',file=sys.stderr)
        sys.exit(1)
