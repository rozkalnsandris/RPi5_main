#!/usr/bin/env python3
"""Root-only disposable Linux CI: real flock order, rsync, age, offline restore."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ops/lib'))
import coloring_pages_replacement_backup_v2 as backup
pub=backup.pub
reservation=backup.reservation


@unittest.skipUnless(os.geteuid()==0 and os.environ.get('REPLACEMENT_BACKUP_ISOLATED_CI')=='1',
                     'only explicitly isolated root CI; never a host backup')
class Tests(unittest.TestCase):
    def test_root_private_backup_source_verification_and_unprivileged_fingerprint(self):
        # Disposable actual root-owned locations. The service identity must
        # be able to stat, but never read, either private source.
        with tempfile.TemporaryDirectory(prefix='cp-private-backup-ci-',dir='/var/lib') as name:
            base=Path(name);base.chmod(0o755)
            lib=base/'lib';lib.mkdir(mode=0o755)
            for name in ('coloring_pages_replacement_runtime_v2.py',
                         'coloring_pages_replacement_publication_v1.py',
                         'coloring_pages_replacement_reservation_v1.py',
                         'coloring_pages_replacement_history_candidate_v1.py'):
                shutil.copyfile(Path(backup.__file__).parent/name,lib/name)
                (lib/name).chmod(0o644)
            core=base/'private-core';wrapper=base/'private-wrapper'
            for p in (core,wrapper):
                p.write_bytes(b'disposable private source');p.chmod(0o750)
            pins={str(p):pub.sha(p.read_bytes()) for p in (core,wrapper)}
            contract_raw=pub.canonical({'schema':'replacement-participants-v2',
                'participants':{'backup-and-restore':{'installed':pins}}})
            contract=base/'contract.json';contract.write_bytes(contract_raw);contract.chmod(0o644)
            with patch.object(backup,'CONTRACT',contract), \
                 patch.object(backup.runtime,'PRIVATE_BACKUP_SOURCES',frozenset(pins)), \
                 patch.object(backup.runtime,'runtime_config',return_value={'participant_contract_sha256':pub.sha(contract_raw)}):
                verified=backup.verify_sources()
                for p in (core,wrapper):
                    code=('import sys; from pathlib import Path; '
                          f'sys.path.insert(0,{str(lib)!r}); '
                          'import coloring_pages_replacement_runtime_v2 as r; '
                          f'p=Path({str(p)!r}); '
                          f'assert r.private_backup_fingerprint(p)=={verified[str(p)]["fingerprint"]!r}; '
                          '\ntry: p.read_bytes()\nexcept PermissionError: print("PRIVATE_DENIED")\nelse: raise AssertionError("private source readable")')
                    result=subprocess.run(['/usr/bin/python3','-I','-c',code],user=65534,group=65534,
                        extra_groups=[],capture_output=True,text=True,timeout=30)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertIn('PRIVATE_DENIED',result.stdout)
                core.write_bytes(b'drifted private source')
                with self.assertRaisesRegex(reservation.Block,'identity drift'):backup.verify_sources()
                core.chmod(0o755)
                with self.assertRaisesRegex(reservation.Block,'unsafe private backup source'):backup.verify_sources()

    def test_serialized_then_encrypted_then_restored(self):
        with tempfile.TemporaryDirectory(prefix='cp-encrypted-backup-ci-') as name:
            base=Path(name)
            content=base/'content'
            trust=base/'trusted';trust.mkdir(mode=0o700)
            checkpoint=trust/'checkpoint.json'
            for rel in ('public','originals','inbox','staging','state/drive-ingest',
                        'state/drive-ingest/'+reservation.ROOT_NAME,'state/admin-publish/page-replacement-evidence',
                        'state/activity-page-replacement/requests','state/activity-page-replacement/staged'):
                (content/rel).mkdir(parents=True,mode=0o700)
            pub.write_once(content/'public/catalog.json',backup.writer.encoded([{'id':'1234567'}]))
            pub.write_once(content/'originals'/'sample.png',b'disposable bytes only')
            pub.write_once(checkpoint,pub.canonical({'schema':'rozkalns.rpi5-main.coloring-pages-replacement-checkpoint.v2',
                'prefix_sha256':backup.EMPTY_PREFIX,'request_id':None,'terminal_sha256':None}))
            os.chown(trust,65534,65534);os.chown(checkpoint,65534,65534)
            publication=content/'state/drive-ingest/.lock'
            publication.touch(mode=0o600);os.chown(publication,65534,65534)
            maintenance=base/'maintenance.lock';maintenance.touch(mode=0o600)
            duplicate=base/'backup.lock';duplicate.touch(mode=0o600)
            payload=base/'.staging-v12.test'/'payload';payload.mkdir(parents=True,mode=0o700)
            restored=base/'restored';restored.mkdir(mode=0o700)
            key=base/'fixture.age.key';encrypted=base/'fixture.tar.gz.age'
            with patch.multiple(backup,ROOT=content,CHECKPOINT=checkpoint,LOCK=publication,
                                MAINTENANCE=maintenance,BACKUP=duplicate):
                # The actual hook cannot run merely because a path/FD exists.
                mfd=os.open(maintenance,os.O_RDWR);bfd=os.open(duplicate,os.O_RDWR)
                os.dup2(bfd,9)
                if bfd!=9: os.close(bfd)
                try:
                    with patch.dict(os.environ,{'RPI5_MAINTENANCE_LOCK_FD':str(mfd)}):
                        with self.assertRaises(reservation.Block): backup.stage(payload)
                        fcntl.flock(mfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        fcntl.flock(9,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        active=publication.parent/reservation.ROOT_NAME/'active'
                        active.mkdir(mode=0o700)
                        with self.assertRaises(reservation.Block): backup.stage(payload)
                        active.rmdir()  # disposable fixture only
                        backup.stage(payload)
                        self.assertTrue((payload/backup.META).is_file())
                finally:
                    os.close(9)
                    if mfd!=9: os.close(mfd)
                # Same streaming tar -> age pipeline as the existing backup core,
                # using an ephemeral synthetic key that is never logged or exported.
                subprocess.run(['age-keygen','-o',str(key)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
                recipient=subprocess.check_output(['age-keygen','-y',str(key)],text=True).strip()
                proc=subprocess.Popen(['tar','--numeric-owner','--acls','--xattrs','-C',str(payload),'-czf','-','.'],
                                      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                with encrypted.open('wb') as out:
                    subprocess.run(['age','-r',recipient],stdin=proc.stdout,stdout=out,stderr=subprocess.DEVNULL,check=True)
                proc.stdout.close();self.assertEqual(proc.wait(timeout=60),0)
                dec=subprocess.Popen(['age','-d','-i',str(key),str(encrypted)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                subprocess.run(['tar','--numeric-owner','--acls','--xattrs','-C',str(restored),'-xzf','-'],
                               stdin=dec.stdout,stderr=subprocess.DEVNULL,check=True)
                dec.stdout.close();self.assertEqual(dec.wait(timeout=60),0)
                self.assertTrue(backup.verify_restored(restored))
                (restored/content.relative_to('/')/'originals'/'sample.png').chmod(0o644)
                with self.assertRaises(reservation.Block): backup.verify_restored(restored)


if __name__=='__main__':
    unittest.main()
