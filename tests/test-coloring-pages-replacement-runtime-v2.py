#!/usr/bin/env python3
"""Source-only transport and checkpoint tests. No Docker or installed paths."""
import os
import hashlib
import configparser
import importlib.util
from importlib.machinery import SourceFileLoader
from contextlib import contextmanager
from types import SimpleNamespace
from pathlib import Path
import sys
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ops/lib'))
import coloring_pages_replacement_runtime_v2 as runtime
import coloring_pages_replacement_public_probe_v2 as public_probe

pub=runtime.pub
reservation=runtime.reservation


def normalize_browser_fixture(root):
    # copytree preserves runner permissions. Normalize only the disposable
    # copies, keeping executable bits but never group/other write or set-id.
    for path in (root,*root.rglob('*')):
        info=path.lstat()
        if stat.S_ISDIR(info.st_mode):
            mode=0o755
        elif stat.S_ISREG(info.st_mode):
            mode=0o755 if info.st_mode & 0o111 else 0o644
        else:
            raise AssertionError('unexpected browser fixture file type')
        path.chmod(mode)


class RuntimeTest(unittest.TestCase):
    def service(self):
        source=Path(__file__).resolve().parents[1]/'ops/systemd/coloring-pages-admin-publish.service'
        unit=configparser.ConfigParser(interpolation=None)
        unit.optionxform=str
        unit.read(source)
        return unit['Service']

    def test_service_contract(self):
        service=self.service()
        self.assertEqual(service['User'],'andris')
        self.assertEqual(service['Group'],'andris')
        self.assertEqual(service['ProtectSystem'],'strict')
        self.assertEqual(service['ProtectHome'],'true')
        self.assertEqual(service['NoNewPrivileges'],'true')
        self.assertEqual(service['PrivateTmp'],'true')
        self.assertEqual(service['UMask'],'0077')
        self.assertEqual(service['ReadWritePaths'].split(),
                         [str(runtime.ROOT),'-'+str(runtime.CHECKPOINT_DIR)])
        self.assertEqual(service['ExecStart'].split(),
                         [str(public_probe.SYSTEM_PYTHON),'-I',
                          '/usr/local/bin/coloring-pages-admin-publish','--serve'])
        self.assertEqual(service['Environment'],
                         'PLAYWRIGHT_BROWSERS_PATH='+str(public_probe.PLAYWRIGHT_BROWSERS))

    def test_real_admin_backend_loader(self):
        source=Path(__file__).resolve().parents[1]
        library=source/'ops/lib'
        import coloring_pages_replacement_coordinator_v2 as coordinator
        loader=SourceFileLoader('replacement_admin_loader_test',str(source/'ops/bin/coloring-pages-admin-publish'))
        spec=importlib.util.spec_from_loader(loader.name,loader)
        admin=importlib.util.module_from_spec(spec);loader.exec_module(admin)
        with tempfile.TemporaryDirectory() as name:
            config=Path(name)/'runtime-v2.json'
            sentinel=object()
            original_lstat=Path.lstat
            def fixture_lstat(path):
                result=original_lstat(path)
                if path==library:
                    # Only the disposable checkout directory owner stands in
                    # for the installed root-owned library; real loader runs.
                    return SimpleNamespace(st_mode=result.st_mode,st_uid=0)
                return result
            with patch.multiple(admin,REPLACEMENT_CONFIG=config,REPLACEMENT_LIBRARY=library), \
                    patch.object(Path,'lstat',fixture_lstat), \
                    patch.object(sys,'path',[p for p in sys.path if p!=str(library)]), \
                    patch.object(coordinator,'ProductionBackend',return_value=sentinel) as construct:
                self.assertIsNone(admin.replacement_backend())
                construct.assert_not_called()
                config.touch()
                self.assertIs(admin.replacement_backend(),sentinel)
                self.assertEqual(sys.path[0],str(library))
                construct.assert_called_once_with()

    @unittest.skipUnless(os.environ.get('REPLACEMENT_SERVICE_SANDBOX_CI')=='1',
                         'real systemd test runs only on disposable root CI')
    def test_service_sandbox_checkpoint(self):
        self.assertEqual(os.geteuid(),0)
        source=Path(__file__).resolve().parents[1]
        service=self.service()
        with tempfile.TemporaryDirectory(prefix='cp-service-ci-',dir='/opt') as name:
            base=Path(name)
            base.chmod(0o755)
            lib=base/'lib';lib.mkdir()
            for name in ('coloring_pages_replacement_runtime_v2.py',
                         'coloring_pages_replacement_publication_v1.py',
                         'coloring_pages_replacement_reservation_v1.py',
                         'coloring_pages_replacement_history_candidate_v1.py'):
                shutil.copyfile(source/'ops/lib'/name,lib/name)
            content=base/'content';content.mkdir(mode=0o700)
            directory=base/'checkpoint';directory.mkdir(mode=0o700)
            outside=base/'outside';outside.mkdir(mode=0o700)
            checkpoint=directory/'checkpoint.json'
            empty={'schema':runtime.CHECKPOINT_SCHEMA,'prefix_sha256':runtime.EMPTY_PREFIX,
                   'terminal_sha256':None,'request_id':None}
            pub.write_once(checkpoint,pub.canonical(empty))
            for path in (content,directory,checkpoint,outside):
                os.chown(path,65534,65534)
            check_code=(
                'import sys, pathlib, os; from pathlib import Path; '
                f'sys.path.insert(0,{str(lib)!r}); '
                'import coloring_pages_replacement_runtime_v2 as r; '
                f'r.ROOT=Path({str(content)!r}); r.CHECKPOINT_DIR=Path({str(directory)!r}); '
                f'r.CHECKPOINT=Path({str(checkpoint)!r}); ')
            def run(paths,code):
                # The actual unit's hardening directives, but ONLY disposable
                # paths/identity. No installed unit, host content or credentials.
                properties=['User=65534','Group=65534','ReadWritePaths='+paths]
                properties += [key+'='+service[key] for key in
                    ('ProtectSystem','ProtectHome','PrivateTmp','NoNewPrivileges','UMask',
                     'RestrictAddressFamilies')]
                args=['systemd-run','--wait','--pipe','--collect','--quiet']
                for prop in properties: args += ['--property='+prop]
                return subprocess.run([*args,'/usr/bin/python3','-I','-c',code],
                                      capture_output=True,text=True,timeout=60)
            # Old sandbox: read succeeds but writeability must block before
            # any reservation or checkpoint.next. Try/except asserts the
            # actual runtime's failure rather than a systemd bootstrap error.
            blocked=run(str(content),check_code+
                '\ntry: r.checkpoint_read()\nexcept r.reservation.Block as exc:\n'
                ' assert str(exc)=="checkpoint storage is not writable in service namespace"\n'
                ' print("CHECKPOINT_BLOCKED")\nelse: raise AssertionError("read-only admitted")\n')
            self.assertEqual(blocked.returncode,0,blocked.stderr)
            self.assertIn('CHECKPOINT_BLOCKED',blocked.stdout)
            allowed=run(f'{content} -{directory}',check_code+
                '\nassert r.checkpoint_read()["prefix_sha256"]==r.EMPTY_PREFIX\n'
                'pending=r.CHECKPOINT_DIR/"probe.next"; pending.write_bytes(b"fixture")\n'
                'os.replace(pending,r.CHECKPOINT_DIR/"probe.json")\n'
                f'assert not os.access({str(outside)!r},os.W_OK,effective_ids=True)\n'
                'print("CHECKPOINT_WRITABLE")\n')
            self.assertEqual(allowed.returncode,0,allowed.stderr)
            self.assertIn('CHECKPOINT_WRITABLE',allowed.stdout)
            self.assertEqual((directory/'probe.json').read_bytes(),b'fixture')
            self.assertEqual(checkpoint.read_bytes(),pub.canonical(empty))
            self.assertFalse((directory/'checkpoint.next').exists())
            missing=run(f'{content} -{base/"not-provisioned"}','print("DISABLED_STARTUP_OK")')
            self.assertEqual(missing.returncode,0,missing.stderr)
            self.assertIn('DISABLED_STARTUP_OK',missing.stdout)
            print('PASS actual systemd sandbox checkpoint writeability and disabled startup')

    @unittest.skipUnless(os.environ.get('REPLACEMENT_SERVICE_BROWSER_CI')=='1',
                         'root-owned browser test runs only on disposable CI')
    def test_service_sandbox_browser(self):
        self.assertEqual(os.geteuid(),0)
        source=Path(__file__).resolve().parents[1]
        service=self.service()
        # These are disposable runner dependency artifacts, not host/user
        # browser profiles. The venv uses the same fixed system interpreter.
        packages=Path(os.environ['REPLACEMENT_CI_BROWSER_PACKAGES']).resolve(strict=True)
        executable=Path(os.environ['REPLACEMENT_CI_BROWSER_EXECUTABLE']).resolve(strict=True)
        self.assertTrue(executable.parents[1].name.startswith('chromium-'))
        # /opt may be runner-controlled. Never relax the real runtime guard
        # or change existing system permissions to accommodate the fixture.
        parent=Path('/var/lib')
        public_probe._root_directory(parent)
        with tempfile.TemporaryDirectory(prefix='cp-browser-ci-',dir=parent) as name:
            base=Path(name);base.chmod(0o755)
            lib=base/'lib';lib.mkdir()
            for name in ('coloring_pages_replacement_public_probe_v2.py',
                         'coloring_pages_replacement_publication_v1.py',
                         'coloring_pages_replacement_reservation_v1.py'):
                shutil.copyfile(source/'ops/lib'/name,lib/name)
            target=base/'browser-python'
            browsers=base/'browser';browsers.mkdir()
            shutil.copytree(packages,target)
            shutil.copytree(executable.parents[1],browsers/executable.parents[1].name)
            for tree in (target,browsers):
                normalize_browser_fixture(tree)
                public_probe._root_directory(tree)
                for path in tree.rglob('*'):
                    public_probe._require_root_controlled(path.lstat(),
                        'browser fixture ownership or mode: '+str(path.relative_to(tree)))
            candidate=browsers/executable.relative_to(executable.parents[2])
            with candidate.open('rb') as stream:
                digest=hashlib.file_digest(stream,'sha256').hexdigest()
            code=(
                'import sys; from pathlib import Path; '
                f'sys.path.insert(0,{str(lib)!r}); '
                'import coloring_pages_replacement_public_probe_v2 as p; '
                f'p.PLAYWRIGHT_PYTHON=Path({str(target)!r}); '
                f'p.PLAYWRIGHT_BROWSERS=Path({str(browsers)!r}); '
                f'p.check_available({digest!r},production=True); '
                'print("ROOT_CONTROLLED_BROWSER=PASS")')
            properties=['User=65534','Group=65534']
            properties += [key+'='+service[key] for key in
                ('ProtectSystem','ProtectHome','PrivateTmp','NoNewPrivileges','UMask',
                 'RestrictAddressFamilies')]
            args=['systemd-run','--wait','--pipe','--collect','--quiet',
                  '--setenv=PLAYWRIGHT_BROWSERS_PATH='+str(browsers)]
            for prop in properties: args += ['--property='+prop]
            result=subprocess.run([*args,'/usr/bin/python3','-I','-c',code],
                                  capture_output=True,text=True,timeout=120)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('ROOT_CONTROLLED_BROWSER=PASS',result.stdout)
            print('PASS actual root-controlled Playwright/Chromium in isolated systemd sandbox')

    def test_browser_fixture_normalization_preserves_bytes_and_executable_bits(self):
        with tempfile.TemporaryDirectory() as name:
            source=Path(name)/'source';source.mkdir();source.chmod(0o775)
            file=source/'package.py';file.write_bytes(b'package');file.chmod(0o664)
            binary=source/'chromium';binary.write_bytes(b'binary');binary.chmod(0o4775)
            copy=Path(name)/'copy';shutil.copytree(source,copy)
            normalize_browser_fixture(copy)
            for path,mode,data in ((copy,0o755,None),(copy/'package.py',0o644,b'package'),
                                   (copy/'chromium',0o755,b'binary')):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),mode)
                if data is not None: self.assertEqual(path.read_bytes(),data)
            self.assertEqual(stat.S_IMODE(source.stat().st_mode),0o775)
            self.assertEqual(stat.S_IMODE(file.stat().st_mode),0o664)
            self.assertEqual(stat.S_IMODE(binary.stat().st_mode),0o4775)

    def config(self):
        return {'schema':runtime.SCHEMA,'counterpart_head':runtime.COUNTERPART_HEAD,
                'writer_sha256':runtime.WRITER_SOURCE,
                'image':runtime.IMAGE_REPO+'@sha256:'+'1'*64,'pillow':'13.0.0',
                'participant_contract_sha256':'a'*64,'participant_evidence_sha256':'b'*64,'browser_sha256':'c'*64}

    def binding(self):
        return {'request_id':'2'*32,'activity_id':'1234567','page_index':2,
                'manifest_sha256':'3'*64,'catalog_sha256':'4'*64,'prepared_sha256':'5'*64,
                'prepared_bytes':1,'executor_digest':'sha256:'+'6'*64,'inventory_sha256':'7'*64}

    def worker(self):
        p=patch.multiple(runtime,runtime_config=lambda:self.config(),
                         host_lock=lambda:{'device':1,'inode':2,'uid':1000,'gid':1000})
        p.start(); self.addCleanup(p.stop)
        return runtime.ImageWorker()

    def test_installed_participant_source_contract(self):
        root=Path(__file__).resolve().parents[1]
        roles=runtime.writer.decode((root/'tests/fixtures/coloring-pages-replacement-participant-paths-v2.json').read_bytes())
        raw=(root/'ops/contracts/coloring-pages-replacement-participants-v2.json').read_bytes()
        contract=runtime.canonical_object(raw)
        self.assertEqual(contract['schema'],'replacement-participants-v2')
        self.assertEqual(set(roles),set(reservation.PARTICIPANTS))
        self.assertEqual(set(contract['participants']),set(roles))
        for name,paths in roles.items():
            pinned=contract['participants'][name]
            self.assertEqual(pinned['status'],reservation.PARTICIPANTS[name])
            self.assertEqual(pinned['installed'],{dst:pub.sha((root/src).read_bytes()) if src else None
                                                  for dst,src in paths.items()})
        self.assertEqual({dst for paths in roles.values() for dst,src in paths.items() if src is None},
                         {'/usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core'})

    def test_private_backup_source_attestation_binds_digest_and_fingerprint(self):
        import coloring_pages_replacement_coordinator_v2 as coordinator
        private=runtime.PRIVATE_BACKUP_SOURCES
        fingerprints={p:list(range(9)) for p in private}
        contract={'schema':'replacement-participants-v2','participants':{
            name:{'status':status,'installed':{p:'b'*64 for p in private} if name=='backup-and-restore' else {}}
            for name,status in reservation.PARTICIPANTS.items()}}
        observed={name:{'status':status,'source_identity_sha256':pub.sha(pub.canonical(contract['participants'][name]['installed'])),
                         'exclusion_or_guard_sha256':'c'*64}
                  for name,status in reservation.PARTICIPANTS.items()}
        observed['backup-and-restore']['private_file_fingerprints']=fingerprints
        def verify():
            contract_raw=pub.canonical(contract)
            attestation={'schema':'replacement-installed-coverage-v2','scope':'ACTUAL_RPI5',
                'contract_sha256':pub.sha(contract_raw),'scheduler_inventory_sha256':'a'*64,
                'direct_writer_exclusion_sha256':'a'*64,'serialized_backup_restore_sha256':'a'*64,
                'participants':observed}
            attestation_raw=pub.canonical(attestation)
            def read(path,*args):
                # The unprivileged coordinator must never open the private sources.
                self.assertIn(path,(coordinator.CONTRACT,coordinator.ATTESTATION))
                return contract_raw if path==coordinator.CONTRACT else attestation_raw
            with patch.object(runtime,'read_fixed',side_effect=read),patch.object(runtime,'safe_dir'), \
                 patch.object(reservation,'missing',return_value=True), \
                 patch.object(runtime,'private_backup_fingerprint',return_value=list(range(9))) as fp:
                result=coordinator.verified_inventory({'participant_contract_sha256':pub.sha(contract_raw),
                    'participant_evidence_sha256':pub.sha(attestation_raw)})
                self.assertEqual({str(c.args[0]) for c in fp.call_args_list},private)
                return result
        self.assertEqual(verify()['backup-and-restore']['status'],'EXCLUDED')
        one=next(iter(private))
        fingerprints[one]=[0]*9
        with self.assertRaisesRegex(reservation.Block,'fingerprint drift'): verify()
        fingerprints[one]=list(range(9))
        del observed['backup-and-restore']['private_file_fingerprints']
        with self.assertRaises(reservation.Block): verify()
        observed['backup-and-restore']['private_file_fingerprints']=fingerprints
        contract['participants']['backup-and-restore']['installed'][one]=None
        with self.assertRaisesRegex(reservation.Block,'invalid installed source pin'): verify()

    def test_exact_counterpart_runtime_source(self):
        path=os.environ.get('REPLACEMENT_RUNTIME_COUNTERPART')
        if not path:
            self.skipTest('exact counterpart checkout supplied by coordinated CI')
        checkout=Path(path).resolve(strict=True)
        names=('coloring_pages_replacement_dispatch.py','coloring_pages_replacement_writer.py',
               'coloring-pages-import','coloring-pages-print-master','coloring_pages_categories.py',
               'coloring_pages_topics.py','coloring_pages_replacement_history_v2.py',
               'coloring_pages_replacement_runtime.py','coloring-pages-replacement')
        digests={name:pub.sha((checkout/'tools'/name).read_bytes()) for name in names}
        for name in ('coloring_pages_replacement_publication_v1.py','coloring_pages_replacement_reservation_v1.py'):
            raw=(checkout/'tests/fixtures/rpi5-replacement'/name).read_bytes()
            self.assertEqual(raw,(Path(reservation.__file__).parent/name).read_bytes())
            digests[name]=pub.sha(raw)
        self.assertEqual(pub.sha(pub.canonical(digests)),runtime.WRITER_SOURCE)

    def test_browser_launch_binds_verified_executable_and_rejects_bad_pin(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'chromium'
            path.write_bytes(b'disposable chromium identity')
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            chromium=SimpleNamespace(executable_path=str(path),launch=Mock())
            # Only ownership and Playwright version are synthetic here; the
            # executable hash, path and launch arguments are independently tested.
            with patch.object(public_probe,'_require_root_controlled'), \
                    patch.object(public_probe.importlib.metadata,'version',return_value='1.64.0'):
                with self.assertRaises(reservation.Block):
                    public_probe.launch_verified_chromium(chromium,'0'*64)
                chromium.launch.assert_not_called()
                self.assertIs(public_probe.launch_verified_chromium(chromium,digest),chromium.launch.return_value)
                chromium.launch.assert_called_once_with(headless=True,executable_path=str(path.resolve()))
                chromium.launch.reset_mock()
                with patch.object(public_probe,'PLAYWRIGHT_BROWSERS',path.parent/'other'):
                    with self.assertRaises(reservation.Block):
                        public_probe.launch_verified_chromium(chromium,digest,production=True)
                    chromium.launch.assert_not_called()
                with patch.object(public_probe,'PLAYWRIGHT_BROWSERS',path.parent):
                    public_probe.launch_verified_chromium(chromium,digest,production=True)
                    chromium.launch.assert_called_once_with(headless=True,executable_path=str(path.resolve()),
                        env={'PATH':'/usr/bin:/bin','HOME':'/tmp','LANG':'C.UTF-8'})
                chromium.launch.reset_mock()
                path.write_bytes(b'different executable')
                with self.assertRaises(reservation.Block):
                    public_probe.launch_verified_chromium(chromium,digest)
                chromium.launch.assert_not_called()

    def test_production_browser_runtime_binds_fixed_package_and_store(self):
        with tempfile.TemporaryDirectory() as name:
            base=Path(name)
            target=base/'browser-python';target.mkdir()
            browsers=base/'browsers';browsers.mkdir()
            package=target/'playwright';package.mkdir()
            origin=package/'__init__.py';origin.touch()
            fake_sys=SimpleNamespace(flags=SimpleNamespace(isolated=1),
                                     executable=sys.executable,path=[])
            distribution=SimpleNamespace(version='1.64.0',locate_file=lambda _:target)
            spec=SimpleNamespace(origin=str(origin))
            with patch.multiple(public_probe,PLAYWRIGHT_PYTHON=target,
                                PLAYWRIGHT_BROWSERS=browsers,SYSTEM_PYTHON=Path(sys.executable),
                                sys=fake_sys),patch.object(public_probe,'_require_root_controlled'), \
                    patch.dict(os.environ,PLAYWRIGHT_BROWSERS_PATH=str(browsers)), \
                    patch.object(public_probe.importlib.util,'find_spec',return_value=spec), \
                    patch.object(public_probe.importlib.metadata,'distribution',return_value=distribution):
                public_probe.require_production_browser_runtime()
                self.assertEqual(fake_sys.path,[str(target)])
                fake_sys.flags.isolated=0
                with self.assertRaises(reservation.Block): public_probe.require_production_browser_runtime()
                fake_sys.flags.isolated=1
                spec.origin=str(base/'untrusted.py')
                with self.assertRaises(reservation.Block): public_probe.require_production_browser_runtime()
                spec.origin=str(origin)
                distribution.version='1.63.0'
                with self.assertRaises(reservation.Block): public_probe.require_production_browser_runtime()
                distribution.version='1.64.0'
                with patch.dict(os.environ,PLAYWRIGHT_BROWSERS_PATH=str(base/'other')):
                    with self.assertRaises(reservation.Block): public_probe.require_production_browser_runtime()

    def test_command_is_restricted_and_no_mount_for_derivation(self):
        worker=self.worker()
        cmd=worker.command(['--derive','2'])
        self.assertIn('--read-only',cmd)
        self.assertIn('--cap-drop',cmd)
        self.assertIn('--pull=never',cmd)
        self.assertIn('none',cmd)
        self.assertNotIn('--mount',cmd)
        self.assertEqual(cmd[-4:],
                         [runtime.ENTRY,self.config()['image'],'--derive','2'])
        with self.assertRaises(reservation.Block):
            worker.command(['--identity'],mount='/tmp/other')
        self.assertTrue(worker.command(['--lock-probe'],mount='ro')[
            worker.command(['--lock-probe'],mount='ro').index('--mount')+1].endswith(',readonly'))

    def test_probe_rejects_wrong_image_and_wrong_inode(self):
        worker=self.worker()
        image={'Os':'linux','Architecture':'arm64','RepoDigests':[self.config()['image']]}
        identity={'schema':'coloring-pages-replacement-runtime-v2','source_sha256':runtime.WRITER_SOURCE,
                  'pillow':'13.0.0'}
        responses=[(1,pub.canonical(image)),(2,pub.canonical(identity)),
                   (3,pub.canonical(dict(worker.lock,inode=999)))]
        with patch.object(runtime,'invoke',side_effect=responses):
            with self.assertRaises(reservation.Block): worker.probe()
        with patch.object(runtime,'invoke',return_value=(1,pub.canonical(dict(image,Architecture='amd64')))):
            with self.assertRaises(reservation.Block): worker.probe()

    def test_no_retry_if_container_remains(self):
        worker=self.worker()
        @contextmanager
        def store(_):
            yield SimpleNamespace(load=lambda:dict(binding=self.binding(),phase='DISPATCH_INTENT',
                                                 evidence={'dispatch_sha256':'8'*64}),check=lambda:None)
        with patch.object(worker,'probe'), patch.object(runtime,'locked_store',store), \
                patch.object(runtime,'checkpoint_read',return_value={'prefix_sha256':'9'*64}), \
                patch.object(runtime,'invoke',side_effect=[
                (1,b''),(42,pub.canonical({'status':'NO_CHANGE'})),(2,b'still-running\n')]) as run:
            with self.assertRaises(reservation.Block):
                worker.execute(self.binding(),'8'*64,'9'*64)
            self.assertEqual(run.call_count,3)
            args=run.call_args_list[1].args[0]
            self.assertIn('--name',args)
            self.assertIn('cp-replacement-'+'2'*32,args)
            data=runtime.writer.decode(run.call_args_list[1].kwargs['data'])
            self.assertEqual(data['binding'],self.binding())
            self.assertEqual(data['lock'],worker.lock)

    def test_checkpoint_roundtrip_and_unresolved_intent(self):
        if os.geteuid()==0:
            self.skipTest('operator context is non-root')
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            directory=root/'checkpoint';directory.mkdir(mode=0o700)
            target=directory/'checkpoint.json'
            empty={'schema':runtime.CHECKPOINT_SCHEMA,'prefix_sha256':runtime.EMPTY_PREFIX,
                   'terminal_sha256':None,'request_id':None}
            pub.write_once(target,pub.canonical(empty))
            lock_parent=root/'state'/'drive-ingest';lock_parent.mkdir(parents=True)
            lock=lock_parent/'.lock';lock.touch(mode=0o600)
            inventory={k:{'status':v,'evidence_sha256':'a'*64} for k,v in reservation.PARTICIPANTS.items()}
            binding=dict(self.binding(),inventory_sha256=reservation.digest_record(inventory))
            actual_safe_dir=runtime.safe_dir
            def safe_dir(path,uid,gid=None,mode=None):
                if path==root and uid==0:
                    uid=os.geteuid() # isolated test stand-in for root-controlled parent
                return actual_safe_dir(path,uid,gid,mode)
            with patch.multiple(runtime,ROOT=root/'content',CHECKPOINT_DIR=directory,CHECKPOINT=target,
                                safe_dir=safe_dir):
                self.assertEqual(runtime.checkpoint_read(),empty)
                actual_statvfs=os.statvfs
                def readonly(path):
                    value=actual_statvfs(path)
                    return SimpleNamespace(f_flag=value.f_flag|os.ST_RDONLY)
                with patch.object(runtime.os,'statvfs',side_effect=readonly):
                    with self.assertRaisesRegex(reservation.Block,'checkpoint storage is not writable'):
                        runtime.checkpoint_read()
                    # The actual coordinator invokes this guard under the
                    # lock immediately before store.reserve, not after dispatch.
                    import coloring_pages_replacement_coordinator_v2 as coordinator
                    backend=coordinator.ProductionBackend.__new__(coordinator.ProductionBackend)
                    backend.inventory=Mock()
                    backend.check_admin=Mock()
                    store=Mock()
                    with self.assertRaisesRegex(reservation.Block,'checkpoint storage is not writable'):
                        backend.check_dispatch(store,runtime.EMPTY_PREFIX,{},b'')
                    backend.check_admin.assert_not_called()
                    store.reserve.assert_not_called()
                with patch.object(runtime.os,'access',return_value=False):
                    with self.assertRaisesRegex(reservation.Block,'checkpoint storage is not writable'):
                        runtime.checkpoint_read()
                self.assertFalse((directory/'checkpoint.next').exists())
                self.assertEqual(target.read_bytes(),pub.canonical(empty))
                with reservation.locked_store(lock,os.geteuid(),os.getegid()) as store:
                    store.reserve(binding,inventory)
                    store.advance(binding,'RESERVED','DISPATCH_INTENT',{'dispatch_sha256':'b'*64})
                    store.advance(binding,'DISPATCH_INTENT','LOCAL_VERIFIED',{'outcome':'NO_CHANGE',
                        'catalog_sha256':'4'*64,'writer_receipt_sha256':'c'*64,'termination_sha256':'d'*64})
                    store.advance(binding,'LOCAL_VERIFIED','SITEMAP_READY',{'catalog_sha256':'4'*64,
                        'prior_sitemap_sha256':'e'*64,'candidate_sitemap_sha256':'e'*64,
                        'generator_sha256':'f'*64,'sitemap_executor_sha256':'a'*64})
                    public={'catalog_sha256':'4'*64,'sitemap_sha256':'e'*64,'public_evidence_sha256':'1'*64}
                    store.advance(binding,'SITEMAP_READY','PUBLIC_VERIFIED',public)
                    terminal=dict(store.load(),phase='RELEASED',previous_sha256=reservation.digest_record(store.load()),
                                  evidence={'terminal_evidence_sha256':pub.sha(pub.canonical(public))})
                    result=runtime.checkpoint_advance(store,empty,terminal,'0'*64)
                    self.assertTrue(store.active.is_dir())
                    store.release(binding,terminal['evidence'])
                    self.assertEqual(runtime.checkpoint_read(),result)
                    with self.assertRaises(reservation.Block):
                        runtime.checkpoint_advance(store,empty,terminal,'1'*64)
                    pub.write_once(directory/'checkpoint.next',b'unresolved')
                    with self.assertRaises(reservation.Block): runtime.checkpoint_read()


if __name__=='__main__':
    unittest.main()
