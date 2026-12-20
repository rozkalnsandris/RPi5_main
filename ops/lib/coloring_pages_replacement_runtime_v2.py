"""Host half of the bound replacement image interface.

Not an independently enabled ADMIN backend. This module has no CLI, installer,
activation writer, Docker pull or cleanup route. The reviewed coordinator must
hold/verify reservations, actual participant coverage and public evidence.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess

import coloring_pages_replacement_publication_v1 as pub
import coloring_pages_replacement_reservation_v1 as reservation
import coloring_pages_replacement_history_candidate_v1 as writer

ROOT = Path('/srv/coloring-pages-content')
LOCK = ROOT / 'state/drive-ingest/.lock'
CHECKPOINT_DIR = Path('/var/lib/coloring-pages-replacement')
CHECKPOINT = CHECKPOINT_DIR / 'checkpoint.json'
DOCKER = '/usr/bin/docker'
ENTRY = '/usr/local/bin/coloring-pages-replacement'
IMAGE_REPO = 'ghcr.io/rozkalnsandris/coloring-pages'
COUNTERPART_HEAD = '206b50a9ec1eb2f0b53834e8eae0126aec32667f'
WRITER_SOURCE = '075b4b02b6c3ab7eb4a15dc10adf28b4780d7298063327f3aa78f2e4333837fa'
EMPTY_PREFIX = pub.sha(pub.canonical([]))
CONFIG = Path('/etc/coloring-pages-replacement/runtime-v2.json')
SCHEMA = 'rozkalns.rpi5-main.coloring-pages-replacement-runtime.v2'
CHECKPOINT_SCHEMA = 'rozkalns.rpi5-main.coloring-pages-replacement-checkpoint.v2'
PRIVATE_BACKUP_SOURCES = frozenset(('/usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core',
                                    '/usr/local/sbin/rpi5-backup'))
require = reservation.require


def fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def safe_dir(path, uid, gid=None, mode=None):
    info = path.lstat()
    require(path.resolve(strict=True) == path and stat.S_ISDIR(info.st_mode)
            and info.st_uid == uid and (gid is None or info.st_gid == gid)
            and not stat.S_IMODE(info.st_mode) & 0o022
            and (mode is None or stat.S_IMODE(info.st_mode) == mode), 'unsafe runtime directory')
    return info


def read_fixed(path, uid, gid, mode, limit):
    before = path.lstat()
    require(path.resolve(strict=True) == path and stat.S_ISREG(before.st_mode)
            and before.st_nlink == 1 and before.st_uid == uid
            and (gid is None or before.st_gid == gid)
            and stat.S_IMODE(before.st_mode) == mode
            and 0 < before.st_size <= limit, 'unsafe runtime file')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC), 'rb') as stream:
        require(fingerprint(os.fstat(stream.fileno())) == fingerprint(before), 'runtime file open drift')
        raw = stream.read(limit + 1)
        require(fingerprint(os.fstat(stream.fileno())) == fingerprint(before), 'runtime file read drift')
    require(len(raw) == before.st_size and fingerprint(path.lstat()) == fingerprint(before),
            'runtime file path drift')
    return raw


def private_backup_fingerprint(path):
    # ADMIN is deliberately unprivileged. Never chmod or disclose the private
    # rendered backup source (it contains host-specific DB bindings).
    for parent in path.parents:
        safe_dir(parent,0)
    info=path.lstat()
    require(path.resolve(strict=True)==path and stat.S_ISREG(info.st_mode)
            and (info.st_uid,info.st_gid,info.st_nlink)==(0,0,1)
            and stat.S_IMODE(info.st_mode)==0o750 and 0<info.st_size<=2*1024*1024,
            'unsafe private backup source')
    return list(fingerprint(info))


def canonical_object(raw):
    obj = writer.decode(raw)
    require(type(obj) is dict and pub.canonical(obj) == raw, 'noncanonical runtime object')
    return obj


def host_lock():
    uid, gid = os.geteuid(), os.getegid()
    require(uid != 0, 'replacement coordinator cannot run as root')
    for path in (ROOT, ROOT/'state', LOCK.parent):
        safe_dir(path, uid, gid)
    info = reservation.identity(LOCK, uid, gid, 0o600)
    require(info.st_size == 0 and LOCK.resolve(strict=True) == LOCK, 'unsafe publication lock')
    return {'device':info.st_dev, 'inode':info.st_ino, 'uid':uid, 'gid':gid}


@contextmanager
def locked_store(expected):
    require(host_lock() == expected, 'host lock drift')
    fd = os.open(LOCK, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    store = None
    try:
        info = os.fstat(fd)
        require((info.st_dev,info.st_ino)==(expected['device'],expected['inode']), 'opened lock drift')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(host_lock() == expected, 'acquired lock drift')
        store = reservation.LockedStore(LOCK, expected['uid'], expected['gid'], fd)
        store.check()
        yield store
        store.check()
        require(host_lock() == expected, 'closed lock drift')
    finally:
        if store is not None:
            store.fd = None
        os.close(fd)


def runtime_config():
    # Only the later reviewed deployment can provision this fixed root-owned
    # file. The request, environment and ADMIN HTTP parameters cannot choose it.
    safe_dir(CONFIG.parent, 0)
    raw = read_fixed(CONFIG, 0, None, 0o644, 16384)
    value = canonical_object(raw)
    require(set(value) == {'schema','counterpart_head','writer_sha256','image','pillow','participant_contract_sha256','participant_evidence_sha256','browser_sha256'}
            and value['schema'] == SCHEMA and value['counterpart_head'] == COUNTERPART_HEAD
            and value['writer_sha256'] == WRITER_SOURCE
            and all(writer.matches(writer.HASH,value[k]) for k in ('participant_contract_sha256','participant_evidence_sha256','browser_sha256'))
            and type(value['image']) is str
            and re.fullmatch(re.escape(IMAGE_REPO)+r'@sha256:[0-9a-f]{64}', value['image'])
            and type(value['pillow']) is str
            and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',value['pillow']), 'runtime pin mismatch')
    return value


def invoke(args, *, data=None, limit=65536, timeout=120):
    # All arguments built by trusted code. No shell, environment overrides,
    # network, pull, arbitrary mount, user-provided command or retry.
    process = subprocess.Popen(args, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
    output, _ = process.communicate(input=data,timeout=timeout)
    require(process.returncode == 0 and len(output) <= limit, 'immutable worker invocation blocked')
    return process.pid,output


class ImageWorker:
    def __init__(self):
        self.config = runtime_config()
        self.lock = host_lock()

    def check(self):
        require(runtime_config()==self.config and host_lock()==self.lock, 'worker configuration drift')

    def command(self, argv, *, mount=None, name=None):
        require(mount in (None,'ro','rw'), 'unexpected mount')
        self.check()
        args=[DOCKER,'run','--rm','--pull=never','--network','none','--read-only',
              '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=64m',
              '--cap-drop','ALL','--security-opt','no-new-privileges:true',
              '--user',f"{self.lock['uid']}:{self.lock['gid']}",'--pids-limit','64',
              '--memory','768m','--env','PYTHONDONTWRITEBYTECODE=1','-i']
        if mount:
            args += ['--mount',f'type=bind,src={ROOT},dst={ROOT}'+(',readonly' if mount=='ro' else '')]
        if name:
            args += ['--name',name]
        return [*args,'--entrypoint',ENTRY,self.config['image'],*argv]

    def probe(self):
        self.check()
        _, raw=invoke([DOCKER,'image','inspect','--format','{{json .}}',self.config['image']],limit=256*1024,timeout=20)
        image=writer.decode(raw)
        require(type(image) is dict and image.get('Os')=='linux' and image.get('Architecture')=='arm64'
                and self.config['image'] in image.get('RepoDigests',[]), 'immutable ARM image not installed')
        _,raw=invoke(self.command(['--identity']),timeout=30)
        require(writer.decode(raw)=={'schema':'coloring-pages-replacement-runtime-v2',
                 'source_sha256':WRITER_SOURCE,'pillow':self.config['pillow']},'writer source or Pillow drift')
        _,raw=invoke(self.command(['--lock-probe'],mount='ro'),timeout=30)
        require(writer.decode(raw)==self.lock,'host/container inode drift')
        self.check()

    def derive(self, prepared, index):
        require(type(index) is int and 1 <= index <= 12 and type(prepared) is bytes
                and 0 < len(prepared)<=writer.MAX_FILE,'derivative input bound')
        _,raw=invoke(self.command(['--derive',str(index)]),data=prepared)
        result=writer.decode(raw)
        roles={'master','print','preview'} | ({'thumb'} if index==1 else set())
        require(type(result) is dict and set(result)==roles
                and all(writer.valid_identity(v) for v in result.values())
                and result['master']==writer.identity(prepared),'independent derivative identity drift')
        self.check()
        return result

    def execute(self,binding,plan_sha256,prefix_sha256):
        reservation.validate_binding(binding)
        require(writer.matches(writer.HASH,plan_sha256) and writer.matches(writer.HASH,prefix_sha256),
                'worker dispatch binding')
        self.probe()
        with locked_store(self.lock) as store:
            current=store.load()
            require(current['binding']==binding and current['phase']=='DISPATCH_INTENT'
                    and current['evidence']=={'dispatch_sha256':plan_sha256}
                    and checkpoint_read()['prefix_sha256']==prefix_sha256, 'host dispatch intent drift')
            store.check()
        name='cp-replacement-'+binding['request_id']
        def absent():
            _,raw=invoke([DOCKER,'ps','-a','--filter','name=^/'+name+'$','--format','{{.ID}}'],timeout=20)
            require(raw==b'', 'replacement container termination unresolved')
        absent()
        # A separate real container reacquires the lock. The shared worker
        # validates the persisted reservation/intent before its private core.
        envelope=pub.canonical({'binding':binding,'plan_sha256':plan_sha256,
                               'writer_sha256':WRITER_SOURCE,'prefix_sha256':prefix_sha256,
                               'lock':self.lock})
        pid,raw=invoke(self.command(['--execute'],mount='rw',name=name),data=envelope,timeout=180)
        absent()
        result=writer.decode(raw)
        require(result=={'status':'NO_CHANGE'} or
                (type(result) is dict and set(result)=={'status','catalog_sha256'}
                 and result['status']=='COMMITTED_LOCAL_ONLY'
                 and writer.matches(writer.HASH,result['catalog_sha256'])), 'worker output drift')
        self.check()
        return pid,result


def checkpoint_read():
    uid,gid=os.geteuid(),os.getegid()
    require(uid!=0,'checkpoint owner')
    safe_dir(CHECKPOINT_DIR.parent,0)
    safe_dir(CHECKPOINT_DIR,uid,gid,0o700)
    require(not CHECKPOINT_DIR.is_relative_to(ROOT),'checkpoint must be external')
    require(reservation.missing(CHECKPOINT_DIR/'checkpoint.next'),'checkpoint intent unresolved')
    value=canonical_object(read_fixed(CHECKPOINT,uid,gid,0o600,16384))
    # Check the effective service mount namespace, not just Unix mode bits.
    # A read-only systemd bind mount can permit reads but block the atomic
    # checkpoint commit after the writer has already changed public content.
    # This is read-only and runs again under the lock before reservation.
    require(not os.statvfs(CHECKPOINT_DIR).f_flag & os.ST_RDONLY
            and not os.statvfs(CHECKPOINT).f_flag & os.ST_RDONLY
            and os.access(CHECKPOINT_DIR,os.W_OK|os.X_OK,effective_ids=True)
            and os.access(CHECKPOINT,os.W_OK,effective_ids=True),
            'checkpoint storage is not writable in service namespace')
    require(set(value)=={'schema','prefix_sha256','terminal_sha256','request_id'}
            and value['schema']==CHECKPOINT_SCHEMA and writer.matches(writer.HASH,value['prefix_sha256'])
            and ((value['prefix_sha256']==EMPTY_PREFIX and value['request_id'] is None
                 and value['terminal_sha256'] is None)
                 or (value['prefix_sha256']!=EMPTY_PREFIX and writer.matches(writer.REQUEST,value['request_id'])
                     and writer.matches(writer.HASH,value['terminal_sha256']))), 'checkpoint shape')
    return value


def checkpoint_advance(store, previous, terminal, new_prefix):
    # Only after independent projected retained validation, BEFORE active release.
    # An interruption leaves active reservation or checkpoint.next and blocks;
    # neither here nor the image can initialize or repair absent evidence.
    store.check()
    require(checkpoint_read()==previous and writer.matches(writer.HASH,new_prefix)
            and new_prefix!=previous['prefix_sha256'],'checkpoint stale or unchanged')
    history=store.history()
    binding=history[0]['binding']
    require(history[-1]['phase']=='PUBLIC_VERIFIED','checkpoint before public verification')
    reservation.validate_record(terminal,binding,5,history)
    require(terminal['evidence']=={'terminal_evidence_sha256':pub.sha(pub.canonical(history[-1]['evidence']))},
            'terminal evidence does not bind public verification')
    value={'schema':CHECKPOINT_SCHEMA,'prefix_sha256':new_prefix,
           'terminal_sha256':reservation.digest_record(terminal),'request_id':binding['request_id']}
    raw=pub.canonical(value)
    pending=CHECKPOINT_DIR/'checkpoint.next'
    before=CHECKPOINT_DIR.lstat()
    pub.write_once(pending,raw)
    store.check()
    require(fingerprint(CHECKPOINT_DIR.lstat())[:5]==fingerprint(before)[:5]
            and canonical_object(read_fixed(CHECKPOINT,os.geteuid(),os.getegid(),0o600,16384))==previous,
            'checkpoint changed before commit')
    os.replace(pending,CHECKPOINT)
    reservation.fsync_dir(CHECKPOINT_DIR)
    require(checkpoint_read()==value,'checkpoint commit drift')
    store.check()
    return value
