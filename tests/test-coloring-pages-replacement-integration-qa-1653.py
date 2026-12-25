#!/usr/bin/env python3
"""Actual replacement fixture -> loopback public/browser/ZIP and rollout blocker QA.

Only disposable data, pinned counterpart source and isolated CI containers.
No installed ADMIN, production catalogue, host backup or native print action.
"""
import base64
import contextlib
import copy
import http.server
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from importlib.machinery import SourceFileLoader
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
COUNTERPART = Path(os.environ["REPLACEMENT_QA_COUNTERPART"]).resolve(strict=True)
COUNTERPART_SHA = "8f863aeb2ebebd83221fffd703f9ebfcfacd8f11"
loader = SourceFileLoader("replacement_execution_tests", str(ROOT / "tests/test-coloring-pages-replacement-execution-v1.py"))
spec = importlib.util.spec_from_loader(loader.name, loader)
fixture = importlib.util.module_from_spec(spec)
loader.exec_module(fixture)
model, lifecycle, pub, reservation, writer = fixture.model, fixture.lifecycle, fixture.pub, fixture.reservation, fixture.writer
ID = fixture.ID
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_bytes(origin, path):
    with HTTP.open(origin + path, timeout=15) as response:
        if response.status != 200 or response.geturl() != origin + path:
            raise AssertionError("unexpected loopback response")
        return response.read()


@contextlib.contextmanager
def site_server(f):
    # Only public static files and the actual fixture public tree are served.
    # No repository checkout, private inbox, originals, state or host paths.
    with tempfile.TemporaryDirectory(prefix="replacement-public-qa-") as name:
        static = Path(name)
        for directory in ("assets", "css", "js"):
            shutil.copytree(COUNTERPART / directory, static / directory)
        for html in COUNTERPART.glob("*.html"):
            shutil.copyfile(html, static / html.name)
        landing = COUNTERPART / "metadata/landing-hero.v1.json"
        if landing.is_file():
            (static / "metadata").mkdir()
            shutil.copyfile(landing, static / "metadata" / landing.name)

        class Handler(http.server.SimpleHTTPRequestHandler):
            extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                              ".mjs": "text/javascript", ".webp": "image/webp"}

            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(static), **kwargs)

            def translate_path(self, path):
                relative = Path(super().translate_path(path)).relative_to(static)
                if relative.as_posix() in ("catalog.json", "sitemap.xml", "categories.json", "topics.json") or relative.parts[:1] == ("media",):
                    return str(f.root / "public" / relative)
                return str(static / relative)

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield "http://127.0.0.1:" + str(server.server_address[1])
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()


def isolated_page(browser, origin, width):
    context = browser.new_context(viewport={"width": width, "height": 900}, service_workers="block")
    # No production origin, external assets or analytics requests leave CI.
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
    return context, context.new_page()


def admin_module():
    loader = SourceFileLoader("replacement_qa_admin", str(ROOT / "ops/bin/coloring-pages-admin-publish"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    admin = importlib.util.module_from_spec(spec)
    loader.exec_module(admin)
    return admin


def container_probe(f):
    image = os.environ["REPLACEMENT_QA_LOCK_IMAGE"]
    if not image.startswith("sha256:") or len(image) != 71:
        raise AssertionError("immutable local CI image ID required")
    code = """
import fcntl, json, os, sys
from pathlib import Path
sys.path.insert(0, '/source')
from coloring_pages_replacement_reservation_v1 import guard_ordinary_writer
path = Path('/fixture/state/drive-ingest/.lock')
fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
try:
    st = os.fstat(fd)
    status = 'FREE'
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        status = 'HELD'
    else:
        try:
            guard_ordinary_writer(path, fd, os.geteuid(), os.getegid())
        except RuntimeError as exc:
            if str(exc) != 'replacement reservation active':
                raise
            status = 'RESERVED'
    print(json.dumps({'inode': [st.st_dev, st.st_ino], 'status': status,
                      'owner': [st.st_uid, st.st_gid], 'mode': st.st_mode & 0o777}))
finally:
    os.close(fd)
"""
    result = subprocess.run(
        ["docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
         "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "32",
         "--memory", "128m", "--cpus", "1", "--user", f"{os.geteuid()}:{os.getegid()}",
         "--env", "PYTHONDONTWRITEBYTECODE=1",
         "--mount", f"type=bind,src={f.root},dst=/fixture",
         "--mount", f"type=bind,src={ROOT / 'ops/lib/coloring_pages_replacement_reservation_v1.py'},dst=/source/coloring_pages_replacement_reservation_v1.py,readonly",
         image, "python3", "-c", code],
        check=True, capture_output=True, text=True, timeout=45)
    observed = json.loads(result.stdout)
    st = f.lock.stat()
    if (observed["inode"] != [st.st_dev, st.st_ino] or observed["owner"] != [st.st_uid, st.st_gid]
            or observed["mode"] != 0o600):
        raise AssertionError("container did not open the same owned lock inode")
    return observed["status"]


class IntegrationQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        head = subprocess.check_output(["git", "-C", str(COUNTERPART), "rev-parse", "HEAD"], text=True).strip()
        if head != COUNTERPART_SHA:
            raise AssertionError("counterpart checkout drift")
        for relative, expected in model.ACTUAL_PINS.items():
            if pub.sha((COUNTERPART / relative).read_bytes()) != expected:
                raise AssertionError("counterpart bytes drift: " + relative)
        model.source_pins()

    def fixture(self, count=3, index=2):
        f = fixture.Fixture(count, index)
        self.addCleanup(f.temp.cleanup)
        return f

    def check_detail_and_gallery(self, browser, origin, entry, width):
        context, page = isolated_page(browser, origin, width)
        try:
            page.goto(origin + "/index.html", wait_until="domcontentloaded")
            # The home page dedupes discovery picks out of the unfiltered
            # gallery (coloring-pages #716), so with a one-entry catalogue
            # the card renders in the picks section instead of [data-gallery].
            card = page.locator('a.preview-image[href*="id=' + ID + '"] img').first
            expect(card).to_have_attribute("src", entry["thumb"], timeout=20000)
            page.goto(origin + "/detail.html?id=" + ID, wait_until="domcontentloaded")
            expect(page.locator("[data-detail-root]")).to_have_attribute("data-loaded-id", ID, timeout=20000)
            buttons = page.locator("[data-detail-page-switcher] [data-page-index]")
            expect(buttons).to_have_count(len(entry["pages"]))
            for index, slot in enumerate(entry["pages"]):
                buttons.nth(index).click()
                expect(buttons.nth(index)).to_have_attribute("aria-pressed", "true")
                expect(page.locator("[data-detail-preview]")).to_have_attribute("src", slot["preview"])
                expect(page.locator("[data-action-png]")).to_have_attribute("href", slot["print"])
                page.wait_for_function(
                    """url => { const image=document.querySelector('[data-detail-preview]');
                    return image && image.getAttribute('src')===url && image.complete && image.naturalWidth>0; }""",
                    arg=slot["preview"])
            self.assertIn("print.html?id=" + ID, page.locator("[data-action-print]").get_attribute("href"))
            self.assertTrue(page.evaluate("() => document.documentElement.scrollWidth <= innerWidth+1"))
        finally:
            context.close()

    def check_print_and_zip(self, browser, origin, f):
        context, page = isolated_page(browser, origin, 1440)
        try:
            page.add_init_script("window.print = () => { throw Error('native print forbidden in QA'); };")
            page.goto(origin + "/print.html?id=" + ID, wait_until="domcontentloaded")
            canvases = page.locator(".print-sheet canvas")
            expect(canvases).to_have_count(len(f.new["pages"]), timeout=60000)
            for i, canvas in enumerate(canvases.all(), 1):
                variant = 99 if i == f.index else i
                observed = canvas.evaluate(
                    """(canvas, variant) => {
                    const x=500+variant*3, ctx=canvas.getContext('2d');
                    return [canvas.width,canvas.height,
                        ...ctx.getImageData(x,900,1,1).data,
                        ...ctx.getImageData(x-1,900,1,1).data];
                    }""", variant)
                self.assertEqual(observed, [2480,3508,0,0,0,255,255,255,255,255])
                self.assertEqual(canvas.locator("xpath=../..").get_attribute("aria-label"),
                                 f"A4-Druckseite {i} von {len(f.new['pages'])}")
            result = page.evaluate("""async id => {
                const {expandBasketForExport} = await import('/js/print-basket-selection.mjs');
                const {prepareBasketPngZip} = await import('/js/print-basket-zip-fetch.mjs');
                const catalog = await (await fetch('/catalog.json',{cache:'no-store'})).json();
                let ordered;
                try { ordered=expandBasketForExport([id],catalog); }
                catch (error) { return {blocked: String(error)}; }
                const zip=await prepareBasketPngZip(ordered,{origin:location.origin});
                const data=await new Promise((resolve,reject)=>{
                    const reader=new FileReader(); reader.onload=()=>resolve(reader.result);
                    reader.onerror=reject; reader.readAsDataURL(new Blob([zip.bytes],{type:'application/zip'}));
                });
                return {paths:ordered.map(p=>p.printUrl),zip:data.split(',')[1]};
            }""", ID)
            if len(f.new["pages"]) > 5:
                self.assertIn("Incomplete or empty basket", result["blocked"])
                return
            paths = [p["print"] for p in f.new["pages"]]
            self.assertEqual(result["paths"], paths)
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(result["zip"], validate=True))) as archive:
                self.assertEqual(archive.namelist(), [f"{i:02}-{ID}.png" for i in range(1,len(paths)+1)])
                self.assertEqual([archive.read(name) for name in archive.namelist()], [f.media[path] for path in paths])
        finally:
            context.close()

    def test_actual_loopback_http_desktop_mobile_print_and_zip(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for count, index in ((2,1),(3,2),(12,12)):
                    with self.subTest(count=count,index=index):
                        f = self.fixture(count,index)
                        with site_server(f) as origin:
                            self.assertEqual(http_bytes(origin,"/catalog.json"), f.before)
                            old_urls = pub.slot_paths(f.old)
                            for url in old_urls:
                                self.assertEqual(http_bytes(origin,url), f.media[url])
                            self.check_detail_and_gallery(browser,origin,f.old,1440)
                            self.assertEqual(fixture.Tests().confirm_admin(f), "VERIFIED")
                            self.assertEqual(http_bytes(origin,"/catalog.json"),f.after)
                            for url, raw in f.media.items():
                                self.assertEqual(http_bytes(origin,url),raw)
                            xml=http_bytes(origin,"/sitemap.xml")
                            self.assertEqual(xml,(f.root/"public/sitemap.xml").read_bytes())
                            f.candidate.validate_xml(xml,f.candidate.expected_previews(pub.parse_catalog(f.after)))
                            for width in (1440,412):
                                self.check_detail_and_gallery(browser,origin,f.new,width)
                            self.check_print_and_zip(browser,origin,f)
                            print(f"PASS actual loopback public fixture: {count} pages, target {index}, desktop/mobile, print, ZIP contract")
            finally:
                browser.close()

    def test_actual_metadata_edit_and_ordinary_import_expose_retained_blocker(self):
        f=self.fixture()
        self.assertEqual(fixture.Tests().confirm_admin(f),"VERIFIED")
        lifecycle.backup_snapshot(f.lock)
        admin=admin_module()
        with patch.object(admin,"CATALOG",f.root/"public/catalog.json"), patch.object(admin,"PUBLISH_LOCK",f.lock), patch.object(admin,"owner_ids",return_value=(os.geteuid(),os.getegid())):
            with admin.acquire_catalog_lock():
                entries, sha=admin.load_catalog()
                entries[0]["title"]="Fixture edited"
                admin.write_catalog(entries,sha)
                saved, new_sha=admin.load_catalog()
                self.assertEqual(saved,[dict(f.new,title="Fixture edited")])
                with self.assertRaises(admin.Stop):
                    admin.write_catalog(entries,sha)
                self.assertEqual(admin.load_catalog(),(saved,new_sha))
        # Ordinary guarded metadata edit succeeds but retained v1 is pinned
        # to the entire earlier catalogue, not a composable history.
        with self.assertRaisesRegex(reservation.Block,"catalogue/live/archive identity drift"):
            lifecycle.backup_snapshot(f.lock)
        other="2345678"
        paths=[f.put(f"inbox/{other}-{i}.png",fixture.prepared_master(i+3)) for i in (1,2)]
        command=[sys.executable,str(model.ACTUAL_FIXTURE/"tools/coloring-pages-import"),*map(str,paths),
                 "--content-root",str(f.root),"--id",other,"--title","Ordinary fixture","--category","lernen"]
        with pub.ordinary_lock(f.lock,os.geteuid(),os.getegid()):
            imported=subprocess.run(command,capture_output=True,text=True,timeout=60,check=True)
            self.assertIn("IMPORTED="+other+" PAGES=2",imported.stdout)
            after=(f.root/"public/catalog.json").read_bytes()
            entries=json.loads(after)
            self.assertEqual(entries[1:],[dict(f.new,title="Fixture edited")])
            self.assertEqual(entries[0]["id"],other)
            self.assertEqual(len(entries[0]["pages"]),2)
            duplicate=subprocess.run(command,capture_output=True,text=True,timeout=60)
            self.assertNotEqual(duplicate.returncode,0)
            self.assertIn("duplicate page id",duplicate.stderr)
            self.assertEqual((f.root/"public/catalog.json").read_bytes(),after)
        for url,raw in f.media.items():
            self.assertEqual((f.root/("public"+url)).read_bytes(),raw)
        print("PASS ordinary import/edit preserve replacement media; BLOCKED retained history after legitimate metadata edit")

    def test_second_distinct_request_fails_before_new_reservation(self):
        f=self.fixture()
        self.assertEqual(fixture.Tests().confirm_admin(f),"VERIFIED")
        token="2"*32
        raw,entry,slots,registries,history=model.state_snapshot(f.root,{"activity_id":ID,"page_index":f.index})
        self.assertTrue(history)
        master=fixture.prepared_master(98)
        manifest=dict(f.manifest,request_id=token,catalog_sha256=pub.sha(raw),
                      old={k:slots[f.index-1][k] for k in ("master","print","preview")},
                      prepared=writer.identity(master),**registries)
        directory=f.root/model.ADMIN/token
        directory.mkdir(mode=0o700)
        record={k:manifest[k] for k in ("request_id","activity_id","page_index","catalog_sha256")}
        record.update(state="DISPATCHING",old_preview=entry["pages"][f.index-1]["preview"],manifest=manifest)
        f.put(directory.relative_to(f.root)/"request.json",writer.encoded(record))
        prepared=f.put(directory.relative_to(f.root)/"prepared.png",master)
        with self.assertRaisesRegex(reservation.Block,"single coordinated execution fixture requires empty prior history"):
            f.backend().execute(manifest,prepared)
        self.assertFalse((f.root/model.RESERVATION/token).exists())
        self.assertEqual((f.root/"public/catalog.json").read_bytes(),raw)
        print("BLOCKED second distinct replacement: prior-history guard, no new reservation")

    def test_serialized_snapshot_tar_roundtrip(self):
        f=self.fixture(2,1)
        self.assertEqual(fixture.Tests().confirm_admin(f),"VERIFIED")
        archive_sha=lifecycle.lifecycle(f.lock,"archive",ID,pub.sha(f.after))
        files,dirs=lifecycle.backup_snapshot(f.lock)
        # Capture was serialized under the actual fixture maintenance, backup
        # and publication locks. Serialize captured bytes to a disposable tar,
        # not to the production encrypted backup or external transport.
        payload=io.BytesIO()
        with tarfile.open(fileobj=payload,mode="w:gz") as archive:
            for path,mode in sorted(dirs.items()):
                if path==".":
                    continue
                info=tarfile.TarInfo(path)
                info.type=tarfile.DIRTYPE
                info.mode=mode
                archive.addfile(info)
            for path,(mode,raw) in sorted(files.items()):
                info=tarfile.TarInfo(path)
                info.mode=mode
                info.size=len(raw)
                archive.addfile(info,io.BytesIO(raw))
        with tempfile.TemporaryDirectory(prefix=pub.FIXTURE_PREFIX) as name:
            restored=Path(name)
            restored.chmod(dirs["."])
            with tarfile.open(fileobj=io.BytesIO(payload.getvalue()),mode="r:gz") as archive:
                members=archive.getmembers()
                self.assertEqual({m.name for m in members},(set(dirs)-{"."})|set(files))
                self.assertEqual(len(members),len(dirs)-1+len(files))
                for member in members:
                    self.assertNotIn("..",Path(member.name).parts)
                    self.assertFalse(Path(member.name).is_absolute())
                    path=restored/member.name
                    if member.isdir():
                        self.assertEqual(member.mode,dirs[member.name])
                        path.mkdir(mode=member.mode)
                        path.chmod(member.mode)
                    else:
                        self.assertTrue(member.isfile())
                        self.assertEqual(member.mode,files[member.name][0])
                        raw=archive.extractfile(member).read()
                        self.assertEqual(raw,files[member.name][1])
                        path.write_bytes(raw)
                        path.chmod(member.mode)
            for lock in lifecycle.LOCKS:
                (restored/lock).touch(mode=0o600)
            lock=restored/lifecycle.LOCK
            self.assertTrue(lifecycle.verify_restored(lock,(files,dirs)))
            self.assertEqual(lifecycle.lifecycle(lock,"restore",ID,archive_sha),pub.sha(f.after))
            self.assertEqual((restored/"public/catalog.json").read_bytes(),f.after)
            for url,raw in f.media.items():
                self.assertEqual((restored/("public"+url)).read_bytes(),raw)
        print("PASS serialized disposable snapshot -> tar.gz -> independently validated restored fixture")

    def test_constrained_container_same_inode_and_reservation_gap(self):
        f=self.fixture()
        self.assertEqual(container_probe(f),"FREE")
        with reservation.locked_store(f.lock,os.geteuid(),os.getegid()):
            self.assertEqual(container_probe(f),"HELD")
        ctx=model.multiprocessing.get_context("spawn")
        test=self
        class ProbeContext:
            def Process(self,**kwargs):
                process=ctx.Process(**kwargs)
                class ProbeProcess:
                    def __getattr__(self,name):
                        return getattr(process,name)
                    def start(self):
                        test.assertEqual(f.phase(),"DISPATCH_INTENT")
                        test.assertEqual(container_probe(f),"RESERVED")
                        process.start()
                return ProbeProcess()
        with patch.object(model.multiprocessing,"get_context",return_value=ProbeContext()):
            self.assertEqual(fixture.Tests().confirm_admin(f),"VERIFIED")
        self.assertEqual(container_probe(f),"FREE")
        print("PASS constrained CI container: exact same inode, flock and durable reservation gap")


if __name__=="__main__":
    unittest.main(verbosity=2)
