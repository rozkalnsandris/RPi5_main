#!/usr/bin/env python3
"""Actual candidate worker + production coordinator on disposable content only."""
import importlib.util
import hashlib
import stat
from importlib.machinery import SourceFileLoader
import os
import re
import json
import threading
import urllib.request
import urllib.error
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import ExitStack, contextmanager

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'ops/lib'))
import coloring_pages_replacement_coordinator_v2 as coordinator
import coloring_pages_replacement_runtime_v2 as runtime
import coloring_pages_replacement_backup_v2 as backup
import coloring_pages_replacement_precommit_recovery_v2 as recovery
runtime_source=Path(os.environ['REPLACEMENT_RUNTIME_COUNTERPART']).resolve(strict=True)
loader=SourceFileLoader('replacement_fixture_1655',str(ROOT/'tests/test-coloring-pages-replacement-integration-1655.py'))
spec=importlib.util.spec_from_loader(loader.name,loader)
fixture=importlib.util.module_from_spec(spec);loader.exec_module(fixture)
pub,writer,reservation=fixture.pub,fixture.writer,fixture.reservation


@contextmanager
def admin_server(admin):
    """Serve the real handler; never invoke its installed-service bootstrap."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), admin.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with patch.object(admin, 'PORT', server.server_address[1]):
            yield 'http://127.0.0.1:' + str(server.server_address[1])
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def http_request(origin, path, *, headers=None, data=None, status=200):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(origin + path, data=data, headers=headers or {})
    try:
        response = opener.open(request, timeout=180)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        assert response.status == status, (path, response.status, status, response.read()[:500])
        assert response.geturl() == origin + path
        return response.read()


def prepare_headers(sha, csrf):
    return {'X-Ausmalwiese-Admin':'1', 'X-Ausmalwiese-CSRF':csrf,
            'If-Match':'"'+sha+'"', 'Content-Type':'image/png'}


def verify_confirmation_guards(test, admin_origin, record):
    """Send actual denied HTTP requests before the genuine user confirmation."""
    token=record['request_id']
    base='/api/catalog/replacement/'+token
    csrf=json.loads(http_request(admin_origin,'/api/session'))['csrf_token']
    headers=dict(prepare_headers(record['catalog_sha256'],csrf),**{'Content-Type':'application/json'})
    payload={'activity_id':record['activity_id'],'page_index':record['page_index'],
             'prepared_sha256':record['prepared']['sha256']}
    data=json.dumps(payload).encode()
    for bad in ({}, {'X-Ausmalwiese-Admin':'1'}, dict(headers,Origin='https://invalid.example'),
                dict(headers,**{'Sec-Fetch-Site':'cross-site'}),
                dict(headers,**{'X-Ausmalwiese-CSRF':'invalid'})):
        http_request(admin_origin,base+'/confirm',headers=bad,data=data,status=403)
    http_request(admin_origin,base+'/preview',status=403)
    http_request(admin_origin,base+'/confirm',headers=dict(headers,**{'If-Match':'"'+'0'*64+'"'}),
        data=data,status=412)
    http_request(admin_origin,base+'/confirm',headers=headers,
        data=json.dumps(dict(payload,prepared_sha256='0'*64)).encode(),status=400)
    test.assertEqual(json.loads(http_request(admin_origin,base,headers={'X-Ausmalwiese-Admin':'1'})),record)
    return headers,data


def native_print_pdf(test, browser, qa, origin, f):
    """Chromium's actual print compositor; no printer or host spooler."""
    from PIL import Image, ImageChops
    from playwright.sync_api import expect
    entry = f.catalog()[0]
    with tempfile.TemporaryDirectory(prefix='cp-native-print-') as name:
        dest=Path(name)
        context,page=qa.isolated_page(browser,origin,1440)
        try:
            page.goto(origin+'/print.html?id='+entry['id'],wait_until='domcontentloaded')
            expect(page.locator('[data-print-button]')).to_be_enabled(timeout=60000)
            expect(page.locator('.print-sheet canvas')).to_have_count(len(entry['pages']))
            page.pdf(path=str(dest/'print.pdf'),prefer_css_page_size=True,print_background=True)
        finally:
            context.close()
        info=subprocess.check_output(['pdfinfo','-f','1','-l',str(len(entry['pages'])),str(dest/'print.pdf')],text=True)
        test.assertRegex(info,rf'(?m)^Pages:\s+{len(entry["pages"])}\s*$')
        sizes=re.findall(r'(?m)^Page\s+\d+ size:\s+([\d.]+) x ([\d.]+) pts',info)
        test.assertEqual(len(sizes),len(entry['pages']))
        for width,height in sizes:
            test.assertAlmostEqual(float(width),210*72/25.4,delta=2)
            test.assertAlmostEqual(float(height),297*72/25.4,delta=2)
        subprocess.run(['pdftoppm','-r','100','-gray',str(dest/'print.pdf'),str(dest/'page')],check=True,timeout=60)
        raster=sorted(dest.glob('page-*.pgm'),key=lambda p:int(p.stem.split('-')[-1]))
        test.assertEqual(len(raster),len(entry['pages']))
        # Fixture artwork uses distinct rectangle widths. Compare the actual
        # printed ink width above the branding footer to each ordered original.
        expected=[]
        for path in entry['pages']:
            with Image.open(f.root/('public'+path['print'])) as original:
                ink=ImageChops.invert(original.convert('L')).point(lambda v:255 if v>128 else 0)
                box=ink.getbbox()
                expected.append((box[2]-box[0])/original.width)
        test.assertGreater(min(abs(a-b) for i,a in enumerate(expected) for b in expected[i+1:]),0.05)
        for file,width in zip(raster,expected):
            with Image.open(file) as output:
                art=output.crop((0,0,output.width,int(output.height*0.84)))
                ink=ImageChops.invert(art.convert('L')).point(lambda v:255 if v>128 else 0)
                box=ink.getbbox()
                test.assertIsNotNone(box)
                test.assertAlmostEqual((box[2]-box[0])/output.width,width,delta=0.012)
        print('PASS native Chromium A4 PDF page count, size and ordered ink')


def browser_replace(test,browser,qa,origin,public_origin,f,variant,width):
    from playwright.sync_api import expect
    context=browser.new_context(viewport={'width':width,'height':900},service_workers='block')
    # ADMIN hardcodes the public origin for preview images. Fulfill just the
    # exact fixture media from the loopback public server; no real DNS/HTTP.
    def route(request):
        url=request.request.url
        if url.startswith('https://ausmalwiese.de/media/'):
            path=url.removeprefix('https://ausmalwiese.de')
            request.fulfill(status=200,content_type='image/png' if path.endswith('.png') else 'image/webp',body=qa.http_bytes(public_origin,path))
        elif url.startswith(origin+'/'):
            path=urllib.parse.urlsplit(url).path
            if (path in ('/','/index.html','/api/session','/api/catalog','/api/categories','/api/archive','/api/activity','/api/jobs/active')
                    or path.startswith('/api/catalog/replacement/') or path.startswith('/assets/fonts/')):
                request.continue_()
            else:
                request.abort()
        else:
            request.abort()
    context.route('**/*',route)
    try:
        page=context.new_page()
        ident=f.catalog()[0]['id']
        page.goto(origin+'/#catalog',wait_until='domcontentloaded')
        page.locator('a[href="#edit/'+ident+'"]').click(timeout=30000)
        action=page.get_by_role('button',name='Replace Page 2 of 3',exact=True)
        expect(action).to_be_enabled(timeout=30000)
        clean_print=f.catalog()[0]['pages'][1]['print']
        expect(page.locator('#editActivityPreviews figure').nth(1).locator('img')).to_have_attribute('src','https://ausmalwiese.de'+clean_print)
        action.click()
        expect(page.locator('#replaceDialog')).to_be_visible()
        expect(page.locator('#replaceOld')).to_have_attribute('src','https://ausmalwiese.de'+clean_print)
        expect(page.locator('#replaceConfirm')).to_be_disabled()
        expect(page.locator('#replaceStatus')).to_have_text('Select one corrected PNG.',timeout=30000)
        expect(page.locator('#replacePrepare')).to_be_disabled()
        expect(page.locator('#replaceFilename')).to_have_text('No file selected')
        expect(page.locator('#replaceTitle')).to_have_text('Replace page 2')
        expect(page.locator('#replaceMeta')).to_have_text('ID '+ident)
        expect(page.locator('#replaceNew')).to_be_hidden()
        expect(page.get_by_text('Preview after preparation',exact=True)).to_be_visible()
        # Check both layouts before real fixture preparation: no horizontal overflow,
        # correctly ordered actions, and both equal-sized comparison frames.
        test.assertTrue(page.locator('#replaceDialog').evaluate("""d=>{
            const r=d.getBoundingClientRect(), frames=[...d.querySelectorAll('.replacement-preview-frame')].map(e=>e.getBoundingClientRect());
            const a=['replacePrepare','replaceConfirm','replaceCancel'].map(id=>document.getElementById(id).getBoundingClientRect());
            return r.left>=0 && r.right<=innerWidth+1 && r.top>=0 && r.bottom<=innerHeight+1
                && d.scrollWidth<=d.clientWidth+1 && frames[0].top===frames[1].top
                && Math.abs(frames[0].width-frames[1].width)<1 && Math.abs(frames[0].height-frames[1].height)<1
                && a[0].left<a[1].left && a[0].top===a[1].top
                && (a[2].top>a[1].top || a[2].left>a[1].left)
                && a.every(b=>b.height>=44);
        }"""))
        filename='corrected-'+'long-name-'*12+'.png'
        page.locator('#replaceFile').set_input_files({'name':filename,'mimeType':'image/png','buffer':fixture.fixture.prepared_master(variant)})
        expect(page.locator('#replaceFilename')).to_have_text(filename)
        expect(page.locator('#replacePrepare')).to_be_enabled()
        test.assertTrue(page.locator('#replaceDialog').evaluate('d=>d.scrollWidth<=d.clientWidth+1'))
        with page.expect_response(lambda response:response.url.endswith('/2/prepare'),timeout=180000) as event:
            page.locator('#replacePrepare').click()
        test.assertEqual(event.value.status,201)
        record=event.value.json()
        verify_confirmation_guards(test,origin,record)
        expect(page.locator('#replaceConfirm')).to_be_enabled(timeout=60000)
        expect(page.locator('#replaceNew')).to_be_visible()
        expect(page.get_by_text('Preview after preparation',exact=True)).to_be_hidden()
        expect(page.locator('#replacePrepare')).to_be_disabled()
        test.assertTrue(page.locator('#replaceOld').evaluate('(img)=>img.complete && img.naturalWidth>0'))
        test.assertTrue(page.locator('#replaceNew').evaluate('(img)=>img.complete && img.naturalWidth>0'))
        test.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
        test.assertTrue(page.locator('#replaceDialog').evaluate('(d)=>d.getBoundingClientRect().width<=innerWidth+1'))
        with page.expect_response(lambda response:response.url.endswith('/'+record['request_id']+'/confirm'),timeout=180000) as event:
            page.locator('#replaceConfirm').click()
        test.assertEqual(event.value.status,200)
        result=event.value.json()
        expect(page.locator('#replaceDialog')).not_to_be_visible(timeout=30000)
        test.assertEqual(result['request_id'],record['request_id'])
        print(f'PASS actual ADMIN browser replacement at {width}px: {result["state"]}')
        return result
    finally:
        context.close()


class Tests(unittest.TestCase):
    def test_candidate_coordinator_checkpoint_and_offline_restore(self):
        if os.geteuid()==0:
            self.skipTest('production worker must run non-root')
        f=fixture.Fixture(variants=(1,50,180))
        self.addCleanup(f.temp.cleanup);self.addCleanup(f.trust.cleanup)
        root=f.root
        # Actual unrelated legacy print migration layout; do not make that
        # activity a replacement target or remove its old immutable print.
        target_id=f.catalog()[0]['id'];legacy_id=fixture.OTHER
        f.import_activity(legacy_id,(10,20))
        # Actual unrelated single-page imports with the two retired spellings.
        single_roles=(('7654321','print','print-a4','png'),('8765432','preview','preview','webp'))
        for ident,_,_,_ in single_roles:
            f.import_activity(ident,(31,))
        entries=f.catalog();legacy=next(e for e in entries if e['id']==legacy_id)
        singles=[]
        for ident,role,stem,suffix in single_roles:
            entry=next(e for e in entries if e['id']==ident)
            self.assertNotIn('pages',entry)
            original=root/('public'+entry[role])
            url=f'/media/{ident}/{stem}-{pub.sha(original.read_bytes())}.{suffix}'
            shutil.copy2(original,root/('public'+url))
            entry[role]=url
            coordinator.retained.verify_tips([entry],{},root=root)
            for invalid in (url+'?x=1',url.replace(ident,'1234567'),
                            url.replace(stem+'-','unknown-'),url.replace(pub.sha(original.read_bytes()),'0'*64)):
                with self.assertRaises((reservation.Block, OSError, writer.ReplacementError)):
                    coordinator.retained.verify_tips([dict(entry,**{role:invalid})],{},root=root)
            with self.assertRaises(reservation.Block):
                coordinator.retained.verify_tips([dict(entry,thumb=f'/media/{ident}/thumb-{"0"*64}.webp')],{},root=root)
            copied=root/('public'+url)
            copied.write_bytes(b'corrupt')
            with self.assertRaises(reservation.Block):
                coordinator.retained.verify_tips([entry],{},root=root)
            shutil.copy2(original,copied)
            singles.append(entry)
        old=legacy['pages'][1]['print'];raw=(root/('public'+old)).read_bytes()
        safe=old[:-4]+'-a4-safe-'+pub.sha(raw)+'.png'
        # Preserve the importer's public file modes: f.put() creates private
        # 0600 fixture evidence and is not the historical migration writer.
        shutil.copy2(root/('public'+old),root/('public'+safe))
        legacy['pages'][1]['print']=safe
        entries.sort(key=lambda e:e['id']!=target_id)
        catalog_path=root/'public/catalog.json'
        self.assertEqual(stat.S_IMODE(catalog_path.stat().st_mode),0o644)
        catalog_path.write_bytes(writer.encoded(entries))
        f.update_sitemap()
        self.assertEqual(stat.S_IMODE(catalog_path.stat().st_mode),0o644)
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

            browser_mode=os.environ.get('REPLACEMENT_RUNTIME_BROWSER')=='1'
            browser_sha256='c'*64
            if browser_mode:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    with Path(pw.chromium.executable_path).open('rb') as stream:
                        browser_sha256=hashlib.file_digest(stream,'sha256').hexdigest()
                # CI Chromium is runner-installed, not the production root-owned
                # capability. Substitute only owner trust; keep real executable
                # bytes, mode, fingerprint, pin, and explicit launch path checked.
                def fixture_browser_control(info,message):
                    reservation.require(info.st_uid in (0,os.geteuid())
                                        and not stat.S_IMODE(info.st_mode)&0o022,message)
                stack.enter_context(patch.object(coordinator.public_probe,'_require_root_controlled',
                                                 side_effect=fixture_browser_control))
                with self.assertRaises(reservation.Block):
                    coordinator.public_probe.check_available('0'*64)
                coordinator.public_probe.check_available(browser_sha256)
                print('PASS actual Chromium executable pin rejection and bound launch')

            class Image:
                def __init__(self):
                    self.lock=runtime.host_lock()
                    self.config={'browser_sha256':browser_sha256}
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
            if not browser_mode:
                stack.enter_context(patch.object(coordinator.public_probe,'check_available'))
            stack.enter_context(patch.object(coordinator.ProductionBackend,'executor_digest',return_value='sha256:'+'b'*64))
            os.environ['REPLACEMENT_QA_COUNTERPART']=str(runtime_source)
            qa_loader=SourceFileLoader('runtime_qa_public',str(ROOT/'tests/test-coloring-pages-replacement-integration-qa-1653.py'))
            qa_spec=importlib.util.spec_from_loader(qa_loader.name,qa_loader)
            qa=importlib.util.module_from_spec(qa_spec);qa_loader.exec_module(qa)
            origin=stack.enter_context(qa.site_server(f))
            stack.enter_context(patch.object(coordinator.public_probe,'ORIGIN',origin))
            if not browser_mode:
                stack.enter_context(patch.object(coordinator.public_probe,'capture',
                    side_effect=lambda root,entry,urls,*,expected_sha256: fixture.capture_bytes(root,entry,urls)))
            loader=SourceFileLoader('runtime_admin',str(ROOT/'ops/bin/coloring-pages-admin-publish'))
            spec=importlib.util.spec_from_loader(loader.name,loader)
            admin=importlib.util.module_from_spec(spec);loader.exec_module(admin)
            stack.enter_context(patch.multiple(admin,CONTENT=root,STATE=root/'state/admin-publish',
                CATALOG=root/'public/catalog.json',PUBLIC=root/'public',MEDIA=root/'public/media',
                ARCHIVE=root/'state/admin-publish/archive',JOBS=root/'state/admin-publish/jobs',
                PUBLISH_LOCK=f.lock,owner_ids=lambda:(os.geteuid(),os.getegid()),
                replacement_is_production=lambda:True))
            # Only image execution transport is substituted, not HTTP,
            # preparation/confirmation functions or the actual ADMIN UI.
            def local_tool(entrypoint,args,uid,gid,**kwargs):
                self.assertEqual(entrypoint,admin.PRINT_MASTER)
                self.assertEqual((uid,gid),(os.geteuid(),os.getegid()))
                return subprocess.run([sys.executable,str(shipped/'coloring-pages-print-master'),*args],
                    capture_output=True,text=True,check=True,timeout=180,umask=0o022).stdout
            stack.enter_context(patch.multiple(admin,
                WEB_ROOT=ROOT/'ops/admin/coloring-pages',
                TAXONOMY_URLS={key:origin+'/'+key+'.json' for key in ('categories','topics')},
                run_tool=local_tool,replacement_backend=lambda:coordinator.ProductionBackend()))
            admin_origin=stack.enter_context(admin_server(admin))
            sha=pub.sha((root/'public/catalog.json').read_bytes())
            raw=fixture.fixture.prepared_master(99)
            prepare='/api/catalog/replacement/'+f.catalog()[0]['id']+'/2/prepare'
            csrf=json.loads(http_request(admin_origin,'/api/session'))['csrf_token']
            headers=prepare_headers(sha,csrf)
            for bad in ({}, {'X-Ausmalwiese-Admin':'1'}, dict(headers,Origin='https://invalid.example'),
                        dict(headers,**{'Sec-Fetch-Site':'cross-site'}),
                        dict(headers,**{'X-Ausmalwiese-CSRF':'invalid'})):
                http_request(admin_origin,prepare,headers=bad,data=raw,status=403)
            http_request(admin_origin,'/api/catalog/replacement/active',status=403)
            http_request(admin_origin,prepare,headers=prepare_headers('0'*64,csrf),data=raw,status=412)
            self.assertEqual(pub.sha((root/'public/catalog.json').read_bytes()),sha)
            self.assertFalse(any((root/coordinator.ADMIN).iterdir()))
            self.assertEqual(runtime.checkpoint_read(),empty)
            print('PASS actual ADMIN HTTP marker, Origin, Fetch Metadata, CSRF and stale revision rejection')
            # One isolated interrupted dispatch before worker start, then a
            # distinct fresh request. Never simulate success for the old token.
            backend=coordinator.ProductionBackend()
            prepared=admin.prepare_replacement(backend,target_id,2,sha,raw)
            token=prepared['request_id']
            approved={'activity_id':target_id,'page_index':2,'prepared_sha256':prepared['prepared']['sha256']}
            with patch.object(coordinator.ProductionBackend,'dispatch',
                              side_effect=reservation.Block('fixture transport stopped before worker')):
                with self.assertRaises(admin.Stop):
                    admin.confirm_replacement(backend,token,sha,approved)
            with backend.locked() as store:
                def prove():
                    return recovery.inspect(root,store,token,checkpoint=runtime.checkpoint_read(),
                        inventory=inventory,executor=backend.executor_digest(),source=backend.writer_source)
                proof=prove()
                archive=root/coordinator.ADMIN/token/'aborted-dispatch'
                self.assertEqual(store.load()['phase'],'DISPATCH_INTENT')
                with self.assertRaises(reservation.Block): store.ordinary_guard()
                self.assertFalse(archive.exists())
                with self.assertRaises(reservation.Block):
                    recovery.recover_fixture(root,store,token,'0'*64,inventory=inventory,
                                             executor=backend.executor_digest(),source=backend.writer_source)
                self.assertFalse(archive.exists())
                marker=root/'staging'/token/'worker-start.json'
                pub.write_once(marker,b'{}')
                with self.assertRaises(reservation.Block): prove()
                marker.unlink()  # isolated negative-test input only
                self.assertEqual(prove(),proof)
                # Interrupted archival in another isolated copy: the active
                # inode must continue blocking ordinary publication.
                with tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as copied:
                    clone=Path(copied)
                    shutil.copytree(root,clone,dirs_exist_ok=True,copy_function=shutil.copy2)
                    clone_lock=clone/'state/drive-ingest/.lock'
                    with reservation.locked_store(clone_lock,os.geteuid(),os.getegid()) as clone_store:
                        def clone_proof():
                            return recovery.inspect(clone,clone_store,token,checkpoint=runtime.checkpoint_read(),
                                inventory=inventory,executor=backend.executor_digest(),source=backend.writer_source)
                        candidate=clone_proof()
                        rename=os.rename
                        def interrupt(source,destination):
                            if source==clone_store.active:
                                raise OSError('fixture interruption before barrier release')
                            return rename(source,destination)
                        with patch.object(recovery.os,'rename',side_effect=interrupt):
                            with self.assertRaises(OSError):
                                recovery.recover_fixture(clone,clone_store,token,recovery.digest(candidate),
                                    inventory=inventory,executor=backend.executor_digest(),source=backend.writer_source)
                        self.assertTrue(clone_store.active.exists())
                        with self.assertRaises(reservation.Block): clone_store.ordinary_guard()
                        self.assertEqual(pub.sha((clone/'public/catalog.json').read_bytes()),sha)
                self.assertEqual(recovery.recover_fixture(root,store,token,recovery.digest(proof),
                    inventory=inventory,executor=backend.executor_digest(),source=backend.writer_source),
                    recovery.digest(proof))
                self.assertEqual(pub.sha((archive/'receipt.json').read_bytes()),recovery.digest(proof))
                self.assertEqual(writer.decode((archive/'admin-dispatch.json').read_bytes())['state'],'DISPATCHING')
                self.assertEqual(writer.decode((archive/'reservation/current.json').read_bytes())['phase'],'DISPATCH_INTENT')
                for name in ('stage','sealed','manifest.json','inbox.png','reservation'):
                    self.assertTrue((archive/name).exists())
                store.ordinary_guard()
            self.assertEqual(admin.replacement_record(token)[1]['state'],'CANCELLED')
            self.assertEqual(pub.sha((root/'public/catalog.json').read_bytes()),sha)
            self.assertEqual(runtime.checkpoint_read(),empty)
            self.assertEqual(backup.checkpoint_prefix(root,checkpoint),runtime.EMPTY_PREFIX)
            with self.assertRaises(admin.ReplacementHTTP):
                admin.confirm_replacement(backend,token,sha,approved)
            print('PASS precommit proof, no worker start, exact archive, unchanged checkpoint/catalogue, no replay')
            if browser_mode:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    browser=coordinator.public_probe.launch_verified_chromium(pw.chromium,browser_sha256)
                    try:
                        for variant,width,terminal in ((99,1440,'VERIFIED'),(98,412,'VERIFIED'),(98,412,'NO_CHANGE')):
                            result=browser_replace(self,browser,qa,admin_origin,origin,f,variant,width)
                            self.assertEqual(result['state'],terminal)
                            self.assertEqual(runtime.checkpoint_read()['request_id'],result['request_id'])
                            self.assertEqual(writer.decode((root/coordinator.ADMIN/result['request_id']/'request.json').read_bytes())['state'],terminal)
                            self.assertFalse((root/coordinator.RES/'active').exists())
                        native_print_pdf(self,browser,qa,origin,f)
                    finally:
                        browser.close()
            else:
                # Local HTTP smoke without a browser. CI requires the real UI/PDF path.
                for variant,terminal in ((99,'VERIFIED'),(98,'VERIFIED'),(98,'NO_CHANGE')):
                    sha=pub.sha((root/'public/catalog.json').read_bytes())
                    headers=prepare_headers(sha,csrf)
                    record=json.loads(http_request(admin_origin,prepare,headers=headers,
                        data=fixture.fixture.prepared_master(variant),status=201))
                    token=record['request_id']
                    confirm='/api/catalog/replacement/'+token+'/confirm'
                    preview=http_request(admin_origin,'/api/catalog/replacement/'+token+'/preview',
                        headers={'X-Ausmalwiese-Admin':'1'})
                    self.assertEqual(writer.identity(preview),record['prepared'])
                    confirm_headers,payload=verify_confirmation_guards(self,admin_origin,record)
                    result=json.loads(http_request(admin_origin,confirm,headers=confirm_headers,data=payload))
                    self.assertEqual(result['state'],terminal)
                    self.assertEqual(runtime.checkpoint_read()['request_id'],token)
                    self.assertEqual(writer.decode((root/coordinator.ADMIN/token/'request.json').read_bytes())['state'],terminal)
                    self.assertFalse((root/coordinator.RES/'active').exists())
                    print('PASS actual HTTP prepare/preview/confirm: '+terminal)
            self.assertEqual(next(e for e in f.catalog() if e['id']==legacy_id),legacy)
            for entry in singles:
                self.assertEqual(next(e for e in f.catalog() if e['id']==entry['id']),entry)
            self.assertEqual((root/('public'+safe)).read_bytes(),(root/('public'+old)).read_bytes())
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
