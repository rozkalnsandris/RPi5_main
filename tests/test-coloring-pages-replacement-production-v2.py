#!/usr/bin/env python3
"""Actual candidate worker + production coordinator on disposable content only."""
import importlib.util
from importlib.machinery import SourceFileLoader
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import ExitStack

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'ops/lib'))
import coloring_pages_replacement_coordinator_v2 as coordinator
import coloring_pages_replacement_runtime_v2 as runtime
import coloring_pages_replacement_backup_v2 as backup
runtime_source=Path(os.environ['REPLACEMENT_RUNTIME_COUNTERPART']).resolve(strict=True)
loader=SourceFileLoader('replacement_fixture_1655',str(ROOT/'tests/test-coloring-pages-replacement-integration-1655.py'))
spec=importlib.util.spec_from_loader(loader.name,loader)
fixture=importlib.util.module_from_spec(spec);loader.exec_module(fixture)
pub,writer,reservation=fixture.pub,fixture.writer,fixture.reservation


class Tests(unittest.TestCase):
    def test_candidate_coordinator_checkpoint_and_offline_restore(self):
        if os.geteuid()==0:
            self.skipTest('production worker must run non-root')
        f=fixture.Fixture()
        self.addCleanup(f.temp.cleanup);self.addCleanup(f.trust.cleanup)
        root=f.root
        for rel in (coordinator.SEALED,coordinator.RES):
            (root/rel).mkdir(mode=0o700)
        trusted=Path(f.trust.name)
        checkpoint=trusted/'checkpoint.json'
        empty={'schema':runtime.CHECKPOINT_SCHEMA,'prefix_sha256':runtime.EMPTY_PREFIX,
               'request_id':None,'terminal_sha256':None}
        pub.write_once(checkpoint,pub.canonical(empty))
        with tempfile.TemporaryDirectory(prefix='cp-worker-runtime-ci-') as name,ExitStack() as stack:
            shipped=Path(name)
            for path in (runtime_source/'tools').iterdir():
                if path.is_file() and (path.name.startswith('coloring_pages_') or path.name in
                    ('coloring-pages-import','coloring-pages-print-master','coloring-pages-replacement')):
                    shutil.copyfile(path,shipped/path.name)
            for path in (runtime_source/'tests/fixtures/rpi5-replacement').glob('*.py'):
                shutil.copyfile(path,shipped/path.name)
            # Fixed root is replaced only inside this disposable subprocess.
            code=("import sys,pathlib,runpy; sys.path.insert(0,sys.argv[1]); "
                  "import coloring_pages_replacement_runtime as r; "
                  "r.ROOT=pathlib.Path(sys.argv[2]); r.LOCK=r.ROOT/'state/drive-ingest/.lock'; "
                  "sys.argv=['worker']+sys.argv[3:]; runpy.run_path(sys.path[0]+'/coloring-pages-replacement',run_name='__main__')")
            def invoke(args,data):
                process=subprocess.Popen([sys.executable,'-c',code,str(shipped),str(root),*args],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                raw,err=process.communicate(data,timeout=120)
                self.assertEqual(process.returncode,0,err.decode()[-1500:])
                return process.pid,writer.decode(raw)

            class Image:
                def __init__(self):
                    self.lock=runtime.host_lock()
                    self.config={'browser_sha256':'c'*64}
                def check(self): pass
                def probe(self): pass
                def derive(self,raw,index): return invoke(['--derive',str(index)],raw)[1]
                def execute(self,binding,plan,prefix):
                    return invoke(['--execute'],pub.canonical({'binding':binding,'plan_sha256':plan,
                        'writer_sha256':runtime.WRITER_SOURCE,'prefix_sha256':prefix,'lock':self.lock}))

            safe_dir=runtime.safe_dir
            def fixture_safe_dir(path,uid,gid=None,mode=None):
                if path==trusted.parent and uid==0:
                    # Only the test trust parent stands in for separately provisioned
                    # root-owned state. Real production code is unchanged.
                    return path.lstat()
                return safe_dir(path,uid,gid,mode)
            stack.enter_context(patch.multiple(runtime,ROOT=root,LOCK=f.lock,CHECKPOINT_DIR=trusted,CHECKPOINT=checkpoint,
                                               safe_dir=fixture_safe_dir,ImageWorker=Image))
            inventory={k:{'status':v,'evidence_sha256':'a'*64} for k,v in reservation.PARTICIPANTS.items()}
            stack.enter_context(patch.object(coordinator,'verified_inventory',return_value=inventory))
            stack.enter_context(patch.object(coordinator.public_probe,'check_available'))
            stack.enter_context(patch.object(coordinator.ProductionBackend,'executor_digest',return_value='sha256:'+'b'*64))
            if os.environ.get('REPLACEMENT_RUNTIME_BROWSER')=='1':
                os.environ['REPLACEMENT_QA_COUNTERPART']=str(runtime_source)
                qa_loader=SourceFileLoader('runtime_qa_public',str(ROOT/'tests/test-coloring-pages-replacement-integration-qa-1653.py'))
                qa_spec=importlib.util.spec_from_loader(qa_loader.name,qa_loader)
                qa=importlib.util.module_from_spec(qa_spec);qa_loader.exec_module(qa)
                origin=stack.enter_context(qa.site_server(f))
                stack.enter_context(patch.object(coordinator.public_probe,'ORIGIN',origin))
            else:
                stack.enter_context(patch.object(coordinator.public_probe,'capture',side_effect=fixture.capture_bytes))
            loader=SourceFileLoader('runtime_admin',str(ROOT/'ops/bin/coloring-pages-admin-publish'))
            spec=importlib.util.spec_from_loader(loader.name,loader)
            admin=importlib.util.module_from_spec(spec);loader.exec_module(admin)
            stack.enter_context(patch.multiple(admin,CONTENT=root,STATE=root/'state/admin-publish',
                CATALOG=root/'public/catalog.json',PUBLIC=root/'public',MEDIA=root/'public/media',
                ARCHIVE=root/'state/admin-publish/archive',JOBS=root/'state/admin-publish/jobs',
                PUBLISH_LOCK=f.lock,owner_ids=lambda:(os.geteuid(),os.getegid()),
                replacement_is_production=lambda:True))
            def replace(token,variant):
                backend=coordinator.ProductionBackend()
                entry=f.catalog()[0]
                with runtime.locked_store(runtime.host_lock()) as store:
                    identity=backend.snapshot_locked(entry,2,store.fd)
                prepared=fixture.fixture.prepared_master(variant)
                manifest=dict(schema='replace-activity-page-v1',request_id=token,activity_id=entry['id'],
                              page_index=2,catalog_sha256=pub.sha((root/'public/catalog.json').read_bytes()),
                              prepared=writer.identity(prepared),**identity)
                directory=root/coordinator.ADMIN/token
                directory.mkdir(mode=0o700)
                rec={k:manifest[k] for k in ('request_id','activity_id','page_index','catalog_sha256')}
                rec.update(state='PREPARED',old_preview=entry['pages'][1]['preview'],manifest=manifest)
                pub.write_once(directory/'request.json',writer.encoded(rec))
                pub.write_once(directory/'prepared.png',prepared)
                view=admin.confirm_replacement(backend,token,manifest['catalog_sha256'],
                    {'activity_id':manifest['activity_id'],'page_index':2,'prepared_sha256':manifest['prepared']['sha256']})
                result=view['state']
                self.assertEqual(writer.decode((directory/'request.json').read_bytes())['state'],result)
                self.assertFalse((root/coordinator.RES/'active').exists())
                self.assertEqual(runtime.checkpoint_read()['request_id'],token)
                return result
            self.assertEqual(replace('1'*32,99),'VERIFIED')
            self.assertEqual(replace('2'*32,98),'VERIFIED')
            self.assertEqual(replace('3'*32,98),'NO_CHANGE')
            self.assertEqual(backup.checkpoint_prefix(root,checkpoint),runtime.checkpoint_read()['prefix_sha256'])
            # Offline full extracted inventory validation; never a host restore.
            with tempfile.TemporaryDirectory(prefix='cp-offline-restore-ci-') as dest:
                payload=Path(dest)
                target=payload/root.relative_to('/')
                saved=payload/checkpoint.relative_to('/')
                target.parent.mkdir(parents=True,exist_ok=True)
                saved.parent.mkdir(parents=True,exist_ok=True)
                shutil.copytree(root,target,copy_function=shutil.copy2)
                shutil.copy2(checkpoint,saved)
                metadata=payload/backup.META;metadata.parent.mkdir()
                pub.write_once(metadata,writer.encoded({'schema':backup.SCHEMA,
                    'prefix_sha256':runtime.checkpoint_read()['prefix_sha256'],
                    'content':backup.inventory(root),'checkpoint':backup.inventory(checkpoint)}))
                with patch.multiple(backup,ROOT=root,CHECKPOINT=checkpoint):
                    self.assertTrue(backup.verify_restored(payload))
                    (target/'public/catalog.json').write_bytes(b'[]')
                    with self.assertRaises((reservation.Block,ValueError)):
                        backup.verify_restored(payload)
            (root/coordinator.RES/'active').mkdir(mode=0o700)
            with self.assertRaises(reservation.Block): backup.checkpoint_prefix(root,checkpoint)


if __name__=='__main__':
    unittest.main()
