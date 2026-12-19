#!/usr/bin/env python3
"""Offline, root-private candidate preparation from the accepted installed V15.

No installation, backup execution, or private binding output. Only a later
owner-authorized operation may use this on RPi5 and install its exact bytes.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
CORE='/usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core'
V15_SHA256='0b844e198311ae6cffd07bb34e9233f0797f55838316cf8ab418bb009fa06c9b'
CONTRACT=ROOT/'ops/contracts/coloring-pages-replacement-participants-v2.json'
ANCHOR=b'mkdir -p "$PAYLOAD/backup-metadata"\n'
VERIFY_ANCHOR='log "Lokālā arhīva decrypt/integritātes tests: OK"\n'.encode()
HOOK=b'''# Coloring Pages: same serialized encrypted backup and mandatory inventory.
replacement_backup_required=0
if [[ -e /etc/coloring-pages-replacement/runtime-v2.json || -L /etc/coloring-pages-replacement/runtime-v2.json ]]; then
    cp_hook=/usr/local/lib/coloring-pages-replacement/coloring_pages_replacement_backup_v2.py
    [[ -f "$cp_hook" && ! -L "$cp_hook" && "$(stat -c '%u:%a' "$cp_hook")" == 0:644 ]] || {
        log "FAIL unsafe Coloring Pages backup hook"; exit 1;
    }
    /usr/bin/python3 -E -s -B "$cp_hook" stage "$PAYLOAD"
    replacement_backup_required=1
fi

'''
VERIFY=b'''if (( replacement_backup_required )); then
    grep -Fxq './backup-metadata/coloring-pages-replacement-v2.json' "$LIST_FILE" || {
        log "FAIL missing Coloring Pages backup inventory"; exit 1;
    }
fi
'''


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def render(base, expected_sha256):
    # The CLI always fixes the real #1605 V15 SHA. The parameter permits exact
    # synthetic V15 generation in tests without private host bindings.
    if sha(base)!=expected_sha256 or not 0<len(base)<=2*1024*1024:
        raise ValueError('unexpected V15 predecessor')
    for marker in (b'V15 (Job Scanner + Kids v3).',b'echo "backup_version=15"',
                   b'\njobscanner_snapshot\n',b'\nkids_snapshot\n',ANCHOR,VERIFY_ANCHOR):
        if base.count(marker)!=1:
            raise ValueError('unexpected V15 source anchor')
    if b'coloring_pages_replacement_backup_v2.py' in base or b'replacement_backup_required' in base:
        raise ValueError('already modified predecessor')
    return base.replace(ANCHOR,HOOK+ANCHOR,1).replace(VERIFY_ANCHOR,VERIFY+VERIFY_ANCHOR,1)


def materialize_contract(template, candidate):
    def canonical(obj):
        return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
    obj=json.loads(template)
    if canonical(obj)!=template or obj['schema']!='replacement-participants-v2':
        raise ValueError('noncanonical participant template')
    pins=obj['participants']['backup-and-restore']['installed']
    if pins[CORE] is not None:
        raise ValueError('participant core already materialized')
    pins[CORE]=sha(candidate)
    return canonical(obj)


def check_parents(path):
    if path.resolve(strict=True)!=path:
        raise ValueError('noncanonical path')
    for parent in path.parents:
        info=parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or stat.S_IMODE(info.st_mode)&0o022:
            raise ValueError('unsafe parent')


def fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,
            info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def read_predecessor(path):
    check_parents(path)
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or (info.st_uid,info.st_gid,info.st_nlink)!=(0,0,1) \
            or stat.S_IMODE(info.st_mode)!=0o750 or not 0<info.st_size<=2*1024*1024:
        raise ValueError('unsafe V15 predecessor')
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as stream:
        if fingerprint(os.fstat(stream.fileno()))!=fingerprint(info):
            raise ValueError('predecessor open drift')
        data=stream.read(2*1024*1024+1)
        if fingerprint(os.fstat(stream.fileno()))!=fingerprint(info):
            raise ValueError('predecessor read drift')
    if len(data)!=info.st_size or fingerprint(path.lstat())!=fingerprint(info):
        raise ValueError('predecessor path drift')
    return data


def write_once(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage-dir',type=Path,required=True,help='existing root-only 0700 directory')
    args=parser.parse_args()
    try:
        stage=args.stage_dir
        if os.geteuid()!=0 or not stage.is_absolute():
            raise ValueError('private root staging required')
        check_parents(stage)
        info=stage.lstat()
        if not stat.S_ISDIR(info.st_mode) or (info.st_uid,info.st_gid)!=(0,0) or stat.S_IMODE(info.st_mode)!=0o700:
            raise ValueError('unsafe private staging')
        candidate=render(read_predecessor(Path(CORE)),V15_SHA256)
        contract=materialize_contract(CONTRACT.read_bytes(),candidate)
        if subprocess.run(['/bin/bash','-n'],input=candidate,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin','LANG':'C'},
                          check=False).returncode:
            raise ValueError('candidate syntax')
        write_once(stage/'backup-core-v15-candidate',candidate)
        write_once(stage/'participants-v2.json',contract)
        print(json.dumps({'core_sha256':sha(candidate),'contract_sha256':sha(contract)},sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError):
        print('V15 replacement backup preparation BLOCKED; no retry or cleanup',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
