"""Actual public consumer verification, called only by the protected coordinator."""
import base64
import hashlib
import importlib.metadata
import os
from pathlib import Path
import stat
import io
import urllib.request
from urllib.parse import urlsplit
import zipfile

from coloring_pages_replacement_publication_v1 import MAX_MEDIA_TOTAL, MAX_BYTES, slot_paths
from coloring_pages_replacement_reservation_v1 import require

ORIGIN = 'https://ausmalwiese.de'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_public(path, limit):
    require(path.startswith('/') and not path.startswith('//') and '?' not in path
            and '#' not in path, 'public response path')
    request=urllib.request.Request(ORIGIN+path,headers={'Cache-Control':'no-cache','Accept-Encoding':'identity'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(request,timeout=20) as response:
        require(response.status==200 and response.geturl()==ORIGIN+path
                and response.headers.get('Content-Encoding','identity')=='identity','public response identity')
        raw=response.read(limit+1)
        require(0<len(raw)<=limit,'public response bound')
        return raw


def _require_root_controlled(info, message):
    require(info.st_uid == 0 and not stat.S_IMODE(info.st_mode) & 0o022, message)


def _fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def launch_verified_chromium(chromium, expected_sha256):
    """Hash and launch the same root-controlled regular Chromium executable."""
    require(importlib.metadata.version('playwright')=='1.64.0','browser dependency pin')
    path=Path(chromium.executable_path).resolve(strict=True)
    for parent in path.parents:
        info=parent.lstat()
        require(stat.S_ISDIR(info.st_mode),'browser ancestor directory')
        _require_root_controlled(info,'browser ancestor control')
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0<info.st_size<=512*1024*1024,
            'browser executable identity')
    _require_root_controlled(info,'browser executable control')
    h=hashlib.sha256()
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as stream:
        require(_fingerprint(os.fstat(stream.fileno()))==_fingerprint(info),'browser executable open drift')
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            h.update(chunk)
        require(_fingerprint(os.fstat(stream.fileno()))==_fingerprint(info),'browser executable read drift')
    require(_fingerprint(path.lstat())==_fingerprint(info) and h.hexdigest()==expected_sha256,
            'browser executable pin drift')
    # The implicit headless launch uses a separate chromium-headless-shell.
    # An explicit executable_path binds the actual process to the hashed file.
    return chromium.launch(headless=True,executable_path=str(path))


def check_available(expected_sha256):
    # No install or download: exact reviewed browser capability must already
    # exist before the first durable reservation. Root owns the executable.
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=launch_verified_chromium(pw.chromium,expected_sha256)
        browser.close()


def capture(root, entry, urls, *, expected_sha256):
    # The browser dependency is a reviewed LIVE capability, never installed here.
    from playwright.sync_api import sync_playwright, expect
    paths=set(slot_paths(entry))
    require(len(urls)==len(set(urls)) and {'/catalog.json','/sitemap.xml'}<=set(urls)
            and paths<=set(urls),'public evidence coverage')
    responses={}
    remaining=MAX_MEDIA_TOTAL+2*MAX_BYTES
    for url in urls:
        require(remaining>0,'public capture byte bound')
        raw=read_public(url,min(remaining,MAX_BYTES))
        remaining-=len(raw)
        responses[url]={'status':200,'body':raw}
    ident=entry['id']
    ordered=None
    with sync_playwright() as pw:
        browser=launch_verified_chromium(pw.chromium,expected_sha256)
        try:
            for width in (1440,412):
                context=browser.new_context(viewport={'width':width,'height':900},
                    service_workers='block',accept_downloads=False)
                try:
                    def guard(route):
                        u=urlsplit(route.request.url)
                        origin=urlsplit(ORIGIN)
                        if (u.scheme,u.netloc)==(origin.scheme,origin.netloc) and route.request.method in ('GET','HEAD'):
                            route.continue_()
                        else:
                            route.abort()
                    context.route('**/*',guard)
                    context.add_init_script("window.print = () => { throw Error('physical print forbidden'); };")
                    page=context.new_page()
                    page.set_default_timeout(20000)
                    page.goto(ORIGIN+'/index.html',wait_until='domcontentloaded')
                    card=page.locator('[data-gallery] a.preview-image[href*="id='+ident+'"] img').first
                    # Older entries may not be rendered on the initial gallery page.
                    # Their catalogue alias and actual public thumb bytes are verified
                    # by the coordinator even when pagination hides the card.
                    page.locator('[data-gallery] a.preview-image').first.wait_for(timeout=20000)
                    if card.count():
                        expect(card).to_have_attribute('src',entry['thumb'])
                    page.goto(ORIGIN+'/detail.html?id='+ident,wait_until='domcontentloaded')
                    expect(page.locator('[data-detail-root]')).to_have_attribute('data-loaded-id',ident)
                    buttons=page.locator('[data-detail-page-switcher] [data-page-index]')
                    expect(buttons).to_have_count(len(entry['pages']))
                    previews,prints=[],[]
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
                    require(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth+1'),
                            'detail horizontal overflow')
                    page.goto(ORIGIN+'/print.html?id='+ident,wait_until='domcontentloaded')
                    canvases=page.locator('.print-sheet canvas')
                    expect(canvases).to_have_count(len(prints),timeout=60000)
                    for i,canvas in enumerate(canvases.all()):
                        # Independently decode the already captured public PNG bytes
                        # and compare the entire RGBA raster, not inferred URL order.
                        encoded=base64.b64encode(responses[prints[i]]['body']).decode('ascii')
                        same=canvas.evaluate("""async (canvas,encoded) => {
                            const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
                            const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
                            if(canvas.width!==bitmap.width || canvas.height!==bitmap.height) return false;
                            const ref=document.createElement('canvas'); ref.width=bitmap.width; ref.height=bitmap.height;
                            ref.getContext('2d').drawImage(bitmap,0,0);bitmap.close();
                            const digest=async c=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',c.getContext('2d').getImageData(0,0,c.width,c.height).data)));
                            return JSON.stringify(await digest(canvas))===JSON.stringify(await digest(ref));
                        }""",encoded)
                        require(same,'actual print raster or page order drift')
                        require(canvas.locator('xpath=../..').get_attribute('aria-label')==f'A4-Druckseite {i+1} von {len(prints)}','print page order')
                    # Verify actual ZIP bytes produced by shipped consumer JS.
                    result=page.evaluate("""async id => {
                        const {expandBasketForExport}=await import('/js/print-basket-selection.mjs');
                        const {prepareBasketPngZip}=await import('/js/print-basket-zip-fetch.mjs');
                        const catalog=await (await fetch('/catalog.json',{cache:'no-store'})).json();
                        const ordered=expandBasketForExport([id],catalog);
                        const zip=await prepareBasketPngZip(ordered,{origin:location.origin});
                        if(zip.bytes.length>128000000) throw Error('ZIP bound');
                        const data=await new Promise((resolve,reject)=>{
                            const reader=new FileReader();reader.onload=()=>resolve(reader.result);
                            reader.onerror=reject;reader.readAsDataURL(new Blob([zip.bytes],{type:'application/zip'}));
                        });
                        return {paths:ordered.map(p=>p.printUrl),zip:data.split(',')[1]};
                    }""",ident)
                    require(result['paths']==prints,'ZIP page order drift')
                    with zipfile.ZipFile(io.BytesIO(base64.b64decode(result['zip'],validate=True))) as archive:
                        names=[f'{i:02}-{ident}.png' for i in range(1,len(prints)+1)]
                        require(archive.namelist()==names,'ZIP entries drift')
                        for name,url in zip(names,prints):
                            require(archive.getinfo(name).file_size==len(responses[url]['body'])
                                    and archive.read(name)==responses[url]['body'],'ZIP byte drift')
                    current={'detail':previews,'print':prints,'zip':result['paths']}
                    require(ordered is None or current==ordered,'desktop/mobile consumer drift')
                    ordered=current
                finally:
                    context.close()
        finally:
            browser.close()
    return {'responses':responses,'orders':ordered}
