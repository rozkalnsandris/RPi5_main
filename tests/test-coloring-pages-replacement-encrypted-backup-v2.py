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


def admin_pair(root, *, inbox='inbox/1234567.png', job='a'*32, page='page-001.png'):
    prepared=root/'state/admin-publish/jobs'/job/'prepared'/page
    prepared.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    target=root/inbox
    target.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    lock=root/'state/drive-ingest/.lock'
    lock.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    if not lock.exists():
        lock.touch(mode=0o600)
        if os.geteuid()==0: os.chown(lock,65534,65534)
    prepared.write_bytes(b'disposable identical master bytes')
    prepared.chmod(0o600)
    if os.geteuid()==0: os.chown(prepared,65534,65534)
    os.link(prepared,target)
    return prepared,target


def legacy_catalog(root):
    activity='7654321';media=root/'public/media'/activity;media.mkdir(parents=True)
    files=b'disposable historical print bytes';digest=pub.sha(files)
    url=f'/media/{activity}/print-2-a4-safe-{digest}.png'
    (media/Path(url).name).write_bytes(files)
    entry={'id':activity,'print':f'/media/{activity}/print-1.png',
           'preview':f'/media/{activity}/preview-1.webp','thumb':f'/media/{activity}/thumb.webp',
           'pages':[{'print':f'/media/{activity}/print-1.png','preview':f'/media/{activity}/preview-1.webp'},
                    {'print':url,'preview':f'/media/{activity}/preview-2.webp'}]}
    return entry,media/Path(url).name


class InheritedLockTests(unittest.TestCase):
    def test_external_flock_inherited_description_only(self):
        # Actual Linux flock(1) exits before inspection, matching V15.
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'lock';path.touch(mode=0o600)
            other=Path(name)/'other';other.touch(mode=0o600)
            with path.open('r+b') as held,path.open('r+b') as unrelated,other.open('r+b') as wrong:
                fd=held.fileno()
                self.assertFalse(backup.descriptor_has_write_flock(fd,path.stat()))
                subprocess.run(['/usr/bin/flock','-n','-x',str(fd)],pass_fds=(fd,),check=True)
                self.assertTrue(backup.descriptor_has_write_flock(fd,path.stat()))
                dup=os.dup(fd)
                try:
                    self.assertTrue(backup.descriptor_has_write_flock(dup,path.stat()))
                    self.assertFalse(backup.descriptor_has_write_flock(unrelated.fileno(),path.stat()))
                    self.assertFalse(backup.descriptor_has_write_flock(fd,other.stat()))
                    self.assertFalse(backup.descriptor_has_write_flock(wrong.fileno(),path.stat()))
                    if os.geteuid()==0:
                        backup.prove_held(fd,path)
                        with self.assertRaisesRegex(reservation.Block,'not proven held'):
                            backup.prove_held(unrelated.fileno(),path)
                        with self.assertRaisesRegex(reservation.Block,'lock identity'):
                            backup.prove_held(fd,other)
                    fcntl.flock(fd,fcntl.LOCK_UN)
                    self.assertFalse(backup.descriptor_has_write_flock(dup,path.stat()))
                    fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
                    self.assertFalse(backup.descriptor_has_write_flock(fd,path.stat()))
                finally:
                    os.close(dup)


class InventoryTests(unittest.TestCase):
    def test_legacy_safe_print_baseline_without_history(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();entry,path=legacy_catalog(root)
            backup.verify_tips([entry],{},root=root)
            with self.assertRaises(reservation.Block):pub.slot_paths(entry)  # target remains refused
            for invalid in (entry['pages'][1]['print'].replace('print-2-', 'print-1-'),
                            entry['pages'][1]['print'].replace('a4-safe-', ''),
                            entry['pages'][1]['print']+'?x=1'):
                broken=dict(entry,pages=[entry['pages'][0],dict(entry['pages'][1],print=invalid)])
                with self.assertRaises(reservation.Block):backup.verify_tips([broken],{},root=root)
            path.write_bytes(b'changed content')
            with self.assertRaisesRegex(reservation.Block,'identity mismatch'):
                backup.verify_tips([entry],{},root=root)

    def test_exact_admin_pairs_and_topology(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve()
            a,b=admin_pair(root)
            c,d=admin_pair(root,inbox='inbox/7654321-12.png',job='b'*32,page='page-012.png')
            first=backup.inventory(root,admin_links=True)
            for left,right in ((a,b),(c,d)):
                self.assertEqual(first[left.relative_to(root).as_posix()]['hardlink_peer'],right.relative_to(root).as_posix())
                self.assertEqual(first[right.relative_to(root).as_posix()]['hardlink_peer'],left.relative_to(root).as_posix())
            with self.assertRaises(reservation.Block):backup.inventory(root)  # strict checkpoint path
            b.unlink();d.unlink()
            os.link(a,d);os.link(c,b)
            self.assertNotEqual(first,backup.inventory(root,admin_links=True))
            # Identical bytes and metadata, but the original topology is gone.
            d.unlink();d.write_bytes(a.read_bytes());d.chmod(0o600)
            if os.geteuid()==0:os.chown(d,65534,65534)
            self.assertNotEqual(first,backup.inventory(root,admin_links=True))

    def test_only_exact_internal_single_pair_is_allowed(self):
        cases=('external','third','wrong_mode','wrong_lock_mode','wrong_job','wrong_inbox','two_inbox','wrong_page')
        if os.geteuid()==0:cases+=('wrong_owner',)
        for case in cases:
            with self.subTest(case=case),tempfile.TemporaryDirectory() as name:
                base=Path(name).resolve();root=base/'content';root.mkdir()
                a,b=admin_pair(root,job='legacy' if case=='wrong_job' else 'a'*32,
                               inbox='inbox/replacement-1234567.png' if case=='wrong_inbox' else 'inbox/1234567.png',
                               page='page-000.png' if case=='wrong_page' else 'page-001.png')
                if case=='external': b.unlink();os.link(a,base/'outside.png')
                if case=='third': os.link(a,root/'third.png')
                if case=='wrong_mode': a.chmod(0o644)
                if case=='wrong_lock_mode': (root/'state/drive-ingest/.lock').chmod(0o644)
                if case=='wrong_owner': os.chown(a,0,0)
                if case=='two_inbox': a.unlink();os.link(b,root/'inbox/7654321.png')
                with self.assertRaises(reservation.Block):backup.inventory(root,admin_links=True)
            # Every case is a disposable local tree, not production data.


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
            entry,legacy=legacy_catalog(content)
            pub.write_once(content/'public/catalog.json',backup.writer.encoded([{'id':'1234567'},entry]))
            pub.write_once(content/'originals'/'sample.png',b'disposable bytes only')
            pub.write_once(checkpoint,pub.canonical({'schema':'rozkalns.rpi5-main.coloring-pages-replacement-checkpoint.v2',
                'prefix_sha256':backup.EMPTY_PREFIX,'request_id':None,'terminal_sha256':None}))
            os.chown(trust,65534,65534);os.chown(checkpoint,65534,65534)
            publication=content/'state/drive-ingest/.lock'
            publication.touch(mode=0o600);os.chown(publication,65534,65534)
            pairs=[admin_pair(content),admin_pair(content,inbox='inbox/7654321-2.png',job='b'*32,page='page-002.png')]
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
                        for inherited in (mfd,9):
                            subprocess.run(['/usr/bin/flock','-n','-x',str(inherited)],
                                           pass_fds=(inherited,),check=True)
                        active=publication.parent/reservation.ROOT_NAME/'active'
                        active.mkdir(mode=0o700)
                        with self.assertRaises(reservation.Block): backup.stage(payload)
                        active.rmdir()  # disposable fixture only
                        backup.stage(payload)
                        self.assertTrue((payload/backup.META).is_file())
                        for master,inbox in pairs:
                            self.assertTrue(os.path.samefile(payload/master.relative_to('/'),payload/inbox.relative_to('/')))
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
                self.assertEqual((restored/legacy.relative_to('/')).read_bytes(),legacy.read_bytes())
                for master,inbox in pairs:
                    self.assertTrue(os.path.samefile(restored/master.relative_to('/'),restored/inbox.relative_to('/')))
                master,inbox=(restored/p.relative_to('/') for p in pairs[0])
                # Break only the restored link, preserving bytes/mode/owner.
                inbox.unlink();inbox.write_bytes(master.read_bytes());inbox.chmod(0o600);os.chown(inbox,65534,65534)
                with self.assertRaises(reservation.Block):backup.verify_restored(restored)
                inbox.unlink();os.link(master,inbox)
                self.assertTrue(backup.verify_restored(restored))
                (restored/content.relative_to('/')/'originals'/'sample.png').chmod(0o644)
                with self.assertRaises(reservation.Block): backup.verify_restored(restored)


if __name__=='__main__':
    unittest.main()
