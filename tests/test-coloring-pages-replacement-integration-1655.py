#!/usr/bin/env python3
"""Actual v2 isolated counterpart integration; no production or host access."""
import copy
import io
import tarfile
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from importlib.machinery import SourceFileLoader

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'ops/lib'))
import coloring_pages_replacement_execution_v2 as v2
import coloring_pages_replacement_lifecycle_v2 as lifecycle
from coloring_pages_replacement_retained_v2 import EMPTY_PREFIX
from coloring_pages_replacement_execution_v1 import pub, reservation, writer
from coloring_pages_replacement_lifecycle_v1 import MAINTENANCE_LOCK,BACKUP_LOCK,scan

loader=SourceFileLoader('replacement_v1_fixture',str(ROOT/'tests/test-coloring-pages-replacement-execution-v1.py'))
spec=importlib.util.spec_from_loader(loader.name,loader)
fixture=importlib.util.module_from_spec(spec);loader.exec_module(fixture)
ID='0123456'
OTHER='2345678'


class Fixture:
    def __init__(self, variants=(1,2,3)):
        self.temp=tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX)
        self.root=Path(self.temp.name)
        self.lock=self.root/'state/drive-ingest/.lock'
        for path in ('public/media','originals','inbox','state/drive-ingest',v2.LEDGER,v2.LEDGER+'/requests',v2.LEDGER+'/staged','state/admin-publish/archive',v2.ADMIN,'staging','state/backup'):
            (self.root/path).mkdir(parents=True,mode=0o700)
        for path in (self.lock,self.root/MAINTENANCE_LOCK,self.root/BACKUP_LOCK):
            path.touch(mode=0o600)
        self.put('public/catalog.json',writer.encoded([]))
        v2.v1.actual_bundle()
        from coloring_pages_categories import seed_from_source,serialize_registry
        from coloring_pages_topics import seed_from_source as seed_topics,serialize_registry as serialize_topics
        self.put('public/categories.json',serialize_registry(seed_from_source(v2.counterpart()/'metadata/categories.json')))
        self.put('public/topics.json',serialize_topics(seed_topics(v2.counterpart()/'metadata/topics.json')))
        self.import_activity(ID,variants)
        self.tokens=[]
        self.trust=tempfile.TemporaryDirectory(prefix='cp-accepted-prefix-')
        self.evidence={k:dict(v,writer_contract_sha256=v2.WRITER_SOURCE) for k,v in fixture.attestations().items()}

    def put(self,path,raw):
        p=self.root/path;p.write_bytes(raw);p.chmod(0o600);return p

    def catalog(self):
        return pub.parse_catalog((self.root/'public/catalog.json').read_bytes())

    def update_sitemap(self):
        path=self.root/'public/catalog.json'
        generator=Path(v2.sitemap.__file__).with_name('coloring_pages_sitemap_generator_candidate_v1.py')
        self.put('public/sitemap.xml',v2.sitemap.invoke_generator(generator,path,pub.sha(path.read_bytes())))

    def import_activity(self,ident,variants):
        paths=[self.put(f'inbox/{ident}-{i}.png',fixture.prepared_master(n)) for i,n in enumerate(variants,1)]
        with pub.ordinary_lock(self.lock,os.geteuid(),os.getegid()):
            result=subprocess.run([sys.executable,str(v2.counterpart()/'tools/coloring-pages-import'),*map(str,paths),
                '--content-root',str(self.root),'--id',ident,'--title','Fixture','--category','lernen'],
                capture_output=True,text=True,check=True,timeout=60)
            assert f'IMPORTED={ident} PAGES={len(paths)}' in result.stdout
            self.update_sitemap()

    def edit(self,ident):
        loader=SourceFileLoader('replacement_qa_admin',str(ROOT/'ops/bin/coloring-pages-admin-publish'))
        spec=importlib.util.spec_from_loader(loader.name,loader);admin=importlib.util.module_from_spec(spec);loader.exec_module(admin)
        with patch.object(admin,'CATALOG',self.root/'public/catalog.json'),patch.object(admin,'PUBLISH_LOCK',self.lock),patch.object(admin,'owner_ids',return_value=(os.geteuid(),os.getegid())):
            with admin.acquire_catalog_lock():
                entries,sha=admin.load_catalog()
                next(e for e in entries if e['id']==ident)['title']='Fixture edited'
                admin.write_catalog(entries,sha)
                self.update_sitemap()

    @property
    def prefix(self):
        previous=EMPTY_PREFIX
        for token in self.tokens:
            raw=(Path(self.trust.name)/f'{token}.json').read_bytes()
            receipt=writer.decode(raw)
            assert raw==pub.canonical(receipt)
            assert receipt['token']==token and receipt['previous']==previous
            assert receipt['terminal'] in ('VERIFIED','NO_CHANGE') and writer.matches(writer.HASH,receipt['checkpoint'])
            previous=receipt['checkpoint']
        return previous

    def run(self,token,ident,slot,variant,capture):
        terminal,checkpoint=v2.execute(self.lock,token,ident,slot,fixture.prepared_master(variant),self.prefix,self.evidence,capture)
        receipt=Path(self.trust.name)/f'{token}.json'
        pub.write_once(receipt,pub.canonical({'previous':self.prefix,'token':token,'terminal':terminal,'checkpoint':checkpoint}))
        self.tokens.append(token)
        assert self.prefix==checkpoint
        lifecycle.backup_snapshot(self.lock,self.prefix)
        return terminal


def capture_bytes(root,entry,urls):
    return {'responses':{u:{'status':200,'body':(root/('public'+u)).read_bytes()} for u in urls},
            'orders':{'detail':[p['preview'] for p in entry['pages']], 'print':[p['print'] for p in entry['pages']], 'zip':[p['print'] for p in entry['pages']]}}


def browser_capture(browser, qa, root, entry, urls):
    import base64
    import io
    import zipfile
    from types import SimpleNamespace
    from PIL import Image
    from playwright.sync_api import expect
    ident=entry['id']
    with qa.site_server(SimpleNamespace(root=root)) as origin:
        responses={u:{'status':200,'body':qa.http_bytes(origin,u)} for u in urls}
        v2.sitemap.validate_xml(responses['/sitemap.xml']['body'],
            v2.sitemap.expected_previews(pub.parse_catalog(responses['/catalog.json']['body'])))
        orders=None
        for width in (1440,412):
            context,page=qa.isolated_page(browser,origin,width)
            try:
                page.goto(origin+'/index.html',wait_until='domcontentloaded')
                # coloring-pages #716 dedupes discovery picks out of the
                # unfiltered gallery; the card may render in the picks section.
                card=page.locator('a.preview-image[href*="id='+ident+'"] img').first
                expect(card).to_have_attribute('src',entry['thumb'],timeout=20000)
                page.goto(origin+'/detail.html?id='+ident,wait_until='domcontentloaded')
                expect(page.locator('[data-detail-root]')).to_have_attribute('data-loaded-id',ident,timeout=20000)
                buttons=page.locator('[data-detail-page-switcher] [data-page-index]')
                expect(buttons).to_have_count(len(entry['pages']))
                previews=[];prints=[]
                for i,slot in enumerate(entry['pages']):
                    buttons.nth(i).click()
                    expect(buttons.nth(i)).to_have_attribute('aria-pressed','true')
                    preview=page.locator('[data-detail-preview]')
                    expect(preview).to_have_attribute('src',slot['preview'])
                    page.wait_for_function("url => { const i=document.querySelector('[data-detail-preview]'); return i.getAttribute('src')===url && i.complete && i.naturalWidth>0; }",arg=slot['preview'])
                    previews.append(preview.get_attribute('src'))
                    link=page.locator('[data-action-png]')
                    expect(link).to_have_attribute('href',slot['print'])
                    prints.append(link.get_attribute('href'))
                assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth+1')
                assert 'print.html?id='+ident in page.locator('[data-action-print]').get_attribute('href')
                page.add_init_script("window.print = () => { throw Error('native print forbidden in QA'); };")
                page.goto(origin+'/print.html?id='+ident,wait_until='domcontentloaded')
                canvases=page.locator('.print-sheet canvas')
                expect(canvases).to_have_count(len(prints),timeout=60000)
                for i,canvas in enumerate(canvases.all()):
                    # Compare the actual rendered page with pixels decoded from
                    # the HTTP-served original; the fixtures contain differing
                    # left-edge positions, so ordering is not inferred solely from URLs.
                    with Image.open(io.BytesIO(responses[prints[i]]['body'])) as image:
                        rgb=image.convert('RGBA')
                        xs=list(range(500,801,3))
                        pixels=[list(rgb.getpixel((x,900))) for x in xs]
                    observed=canvas.evaluate("(canvas,xs) => [canvas.width,canvas.height,xs.map(x => Array.from(canvas.getContext('2d').getImageData(x,900,1,1).data))]",xs)
                    assert observed==[2480,3508,pixels]
                    assert canvas.locator('xpath=../..').get_attribute('aria-label')==f'A4-Druckseite {i+1} von {len(prints)}'
                result=page.evaluate("""async id => {
                    const {expandBasketForExport}=await import('/js/print-basket-selection.mjs');
                    const {prepareBasketPngZip}=await import('/js/print-basket-zip-fetch.mjs');
                    const catalog=await (await fetch('/catalog.json',{cache:'no-store'})).json();
                    const ordered=expandBasketForExport([id],catalog);
                    const zip=await prepareBasketPngZip(ordered,{origin:location.origin});
                    const data=await new Promise((resolve,reject)=>{
                        const reader=new FileReader();reader.onload=()=>resolve(reader.result);
                        reader.onerror=reject;reader.readAsDataURL(new Blob([zip.bytes],{type:'application/zip'}));
                    });
                    return {paths:ordered.map(p=>p.printUrl),zip:data.split(',')[1]};
                }""",ident)
                with zipfile.ZipFile(io.BytesIO(base64.b64decode(result['zip'],validate=True))) as archive:
                    assert archive.namelist()==[f'{i:02}-{ident}.png' for i in range(1,len(prints)+1)]
                    assert [archive.read(n) for n in archive.namelist()]==[responses[u]['body'] for u in prints]
                observed={'detail':previews,'print':prints,'zip':result['paths']}
                assert orders is None or orders==observed
                orders=observed
            finally:
                context.close()
        return {'responses':responses,'orders':orders}


class Integration(unittest.TestCase):
    def setUp(self):
        if os.environ.get('REPLACEMENT_V2_SMOKE_ONLY')=='1':
            self.capture=capture_bytes
            return
        from playwright.sync_api import sync_playwright
        os.environ['REPLACEMENT_QA_COUNTERPART']=str(v2.counterpart())
        qa_loader=SourceFileLoader('replacement_qa_1653',str(ROOT/'tests/test-coloring-pages-replacement-integration-qa-1653.py'))
        qa_spec=importlib.util.spec_from_loader(qa_loader.name,qa_loader);qa=importlib.util.module_from_spec(qa_spec);qa_loader.exec_module(qa)
        self.assertEqual(subprocess.check_output(['git','-C',str(v2.counterpart()),'rev-parse','HEAD'],text=True).strip(),v2.ACTUAL_BASE)
        pw=sync_playwright().start();self.addCleanup(pw.stop)
        browser=pw.chromium.launch();self.addCleanup(browser.close)
        self.capture=lambda root,entry,urls:browser_capture(browser,qa,root,entry,urls)

    def make_fixture(self):
        f=Fixture();self.addCleanup(f.temp.cleanup);self.addCleanup(f.trust.cleanup);return f

    def test_composable(self):
        f=self.make_fixture()
        self.assertEqual(f.run('1'*32,ID,2,99,self.capture),'VERIFIED')
        historic=scan(f.root)[0]
        f.import_activity(OTHER,[4,5]);f.edit(ID)
        self.assertEqual(f.run('2'*32,ID,2,98,self.capture),'VERIFIED')
        self.assertEqual(f.run('3'*32,ID,1,97,self.capture),'VERIFIED')
        self.assertEqual(f.run('4'*32,OTHER,2,96,self.capture),'VERIFIED')
        before=f.catalog()
        self.assertEqual(f.run('5'*32,OTHER,2,96,self.capture),'NO_CHANGE')
        self.assertEqual(f.catalog(),before)
        self.assertEqual(next(e for e in before if e['id']==ID)['title'],'Fixture edited')
        current=scan(f.root)[0]
        for path,value in historic.items():
            if path not in ('public/catalog.json','public/sitemap.xml'):
                self.assertEqual(current[path],value,path)
        with self.assertRaises((ValueError,reservation.Block)):
            lifecycle.backup_snapshot(f.lock,EMPTY_PREFIX)
        with self.assertRaises((ValueError,reservation.Block)):
            v2.execute(f.lock,'5'*32,OTHER,2,fixture.prepared_master(96),f.prefix,f.evidence,self.capture)
        # Reject forged predecessor, orphan/mixed layout, missing and altered
        # retained evidence without mutating the accepted test fixture.
        files,dirs=lifecycle.backup_snapshot(f.lock,f.prefix)
        plan_path='staging/'+('2'*32)+'/plan.json'
        plan=writer.decode(files[plan_path][1]); plan['prefix_sha256']=EMPTY_PREFIX
        for name,invalid_files,invalid_dirs in (
            ('fork',dict(files,**{plan_path:(0o600,pub.canonical(plan))}),dirs),
            ('orphan',dict(files,**{'staging/orphan.json':(0o600,b'{}')}),dirs),
            ('mixed layout',dict(files,**{'staging/manifest.json':(0o600,b'{}')}),dirs),
            ('missing no-change',{k:v for k,v in files.items() if k!='staging/'+('5'*32)+'/termination.json'},dirs),
            ('altered registry',dict(files,**{'staging/'+('1'*32)+'/categories.json':(0o600,b'{}')}),dirs),
        ):
            with self.subTest(name=name),self.assertRaises((ValueError,reservation.Block)):
                lifecycle.validate(f.root,invalid_files,invalid_dirs,f.prefix)
        from coloring_pages_replacement_retained_v2 import verify_tips
        history=writer.scan_history(f.root,f.root/v2.LEDGER,f.root/v2.LEDGER/'requests')
        rolled=copy.deepcopy(f.catalog())
        entry=next(e for e in rolled if e['id']==ID)
        entry['pages'][1]={'print':f'/media/{ID}/print-2.png','preview':f'/media/{ID}/preview-2.webp'}
        with self.assertRaises((ValueError,reservation.Block)):
            verify_tips(rolled,history)
        # Exact terminal history survives archive and serialized restore.
        archived=lifecycle.lifecycle(f.lock,'archive',ID,pub.sha((f.root/'public/catalog.json').read_bytes()),f.prefix)
        self.assertNotIn(ID,[e['id'] for e in f.catalog()])
        with self.assertRaises((ValueError,reservation.Block)):
            v2.execute(f.lock,'6'*32,OTHER,2,fixture.prepared_master(95),f.prefix,f.evidence,self.capture)
        saved=lifecycle.backup_snapshot(f.lock,f.prefix)
        files,dirs=saved
        accepted_receipts={f'{t}.json':(Path(f.trust.name)/f'{t}.json').read_bytes() for t in f.tokens}
        payload=io.BytesIO()
        with tarfile.open(fileobj=payload,mode='w:gz') as archive:
            for path,mode in sorted(dirs.items()):
                if path=='.':
                    continue
                info=tarfile.TarInfo('fixture/'+path);info.type=tarfile.DIRTYPE;info.mode=mode;archive.addfile(info)
            for path,(mode,raw) in sorted(files.items()):
                info=tarfile.TarInfo('fixture/'+path);info.mode=mode;info.size=len(raw);archive.addfile(info,io.BytesIO(raw))
            for path,raw in accepted_receipts.items():
                info=tarfile.TarInfo('accepted/'+path);info.mode=0o600;info.size=len(raw);archive.addfile(info,io.BytesIO(raw))
        with tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as temp:
            restored=Path(temp);restored.chmod(dirs['.'])
            with tarfile.open(fileobj=io.BytesIO(payload.getvalue()),mode='r:gz') as archive:
                members=archive.getmembers()
                expected={'fixture/'+p for p in (set(files)|set(dirs))- {'.'}}|{'accepted/'+p for p in accepted_receipts}
                self.assertEqual({m.name for m in members},expected)
                self.assertEqual(len(members),len(expected))
                for member in members:
                    self.assertNotIn('..',Path(member.name).parts)
                    self.assertFalse(Path(member.name).is_absolute())
                    kind,relative=member.name.split('/',1)
                    if kind=='accepted':
                        self.assertTrue(member.isfile())
                        self.assertEqual(member.mode,0o600)
                        # Backup copy is compared with independently retained
                        # trusted receipts; it cannot authorize its own prefix.
                        self.assertEqual(archive.extractfile(member).read(),accepted_receipts[relative])
                        continue
                    target=restored/relative
                    if member.isdir():
                        self.assertEqual(member.mode,dirs[relative])
                        target.mkdir(mode=member.mode);target.chmod(member.mode)
                    else:
                        self.assertTrue(member.isfile())
                        self.assertEqual(member.mode,files[relative][0])
                        raw=archive.extractfile(member).read()
                        self.assertEqual(raw,files[relative][1])
                        target.write_bytes(raw);target.chmod(member.mode)
            for relative in ('state/drive-ingest/.lock',MAINTENANCE_LOCK,BACKUP_LOCK):
                (restored/relative).touch(mode=0o600)
            restore_lock=restored/'state/drive-ingest/.lock'
            self.assertTrue(lifecycle.verify_restored(restore_lock,saved,f.prefix))
            lifecycle.lifecycle(restore_lock,'restore',ID,archived,f.prefix)
            live=pub.parse_catalog((restored/'public/catalog.json').read_bytes())
            self.assertEqual({e['id']:e for e in live},{e['id']:e for e in before})
            with self.assertRaises((ValueError,reservation.Block)):
                v2.execute(restore_lock,'6'*32,ID,1,fixture.prepared_master(95),f.prefix,f.evidence,self.capture)
            lifecycle.backup_snapshot(restore_lock,f.prefix)
            # Deliberate negative fixture evidence only. No repair or retry.
            (restored/'staging'/('5'*32)/'termination.json').unlink()
            with self.assertRaises((ValueError,reservation.Block)):
                lifecycle.backup_snapshot(restore_lock,f.prefix)


if __name__=='__main__':
    unittest.main()
