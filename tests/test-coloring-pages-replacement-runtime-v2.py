#!/usr/bin/env python3
"""Source-only transport and checkpoint tests. No Docker or installed paths."""
import os
import hashlib
from contextlib import contextmanager
from types import SimpleNamespace
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ops/lib'))
import coloring_pages_replacement_runtime_v2 as runtime
import coloring_pages_replacement_public_probe_v2 as public_probe

pub=runtime.pub
reservation=runtime.reservation


class RuntimeTest(unittest.TestCase):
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
            self.assertEqual(pinned['installed'],{dst:pub.sha((root/src).read_bytes()) for dst,src in paths.items()})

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
                path.write_bytes(b'different executable')
                with self.assertRaises(reservation.Block):
                    public_probe.launch_verified_chromium(chromium,digest)
                chromium.launch.assert_not_called()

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
