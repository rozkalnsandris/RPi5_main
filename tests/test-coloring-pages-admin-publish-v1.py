#!/usr/bin/env python3
import importlib.util, json, os, re, stat, subprocess, tempfile, unittest, zipfile
from types import SimpleNamespace
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch
from email.message import Message
from io import BytesIO

ROOT=Path(__file__).resolve().parents[1]
MODULE=ROOT/"ops/bin/coloring-pages-admin-publish"
loader=SourceFileLoader("admin_publish",str(MODULE))
spec=importlib.util.spec_from_loader(loader.name,loader)
admin=importlib.util.module_from_spec(spec);loader.exec_module(admin)

def png_stub(w=1024,h=1536):
    import struct
    return admin.PNG_SIG + b"\x00\x00\x00\rIHDR" + struct.pack(">II",w,h) + b"\x08\x02\x00\x00\x00" + b"x"*64

class Tests(unittest.TestCase):
    def make_zip(self,entries):
        p=Path(self.tmp.name)/"x.zip"
        with zipfile.ZipFile(p,"w",zipfile.ZIP_DEFLATED) as z:
            for n,b in entries:z.writestr(n,b)
        return p
    def setUp(self):self.tmp=tempfile.TemporaryDirectory()
    def tearDown(self):self.tmp.cleanup()
    def test_good_zip(self):
        z=self.make_zip([("1-reh.png",png_stub()),("2-fuchs.png",png_stub())]);out=Path(self.tmp.name)/"u";out.mkdir()
        result=admin.stage_zip(z,out)
        self.assertEqual(result["count"],2);self.assertEqual(result["files"][0]["title"],"Reh")
    def test_nested_rejected(self):
        z=self.make_zip([("../evil.png",png_stub())]);out=Path(self.tmp.name)/"u";out.mkdir()
        with self.assertRaises(admin.Stop):admin.stage_zip(z,out)
    def test_non_png_rejected(self):
        z=self.make_zip([("x.txt",b"x")]);out=Path(self.tmp.name)/"u";out.mkdir()
        with self.assertRaises(admin.Stop):admin.stage_zip(z,out)
    def test_bad_dimensions_rejected(self):
        z=self.make_zip([("x.png",png_stub(100,100))]);out=Path(self.tmp.name)/"u";out.mkdir()
        with self.assertRaises(admin.Stop):admin.stage_zip(z,out)
    def test_titles(self):
        self.assertEqual(admin.title_from_name("01-mein_fuchs.png"),"Mein Fuchs")
        self.assertEqual(admin.validate_title("  Mein   Bild  "),"Mein Bild")
    def test_ids_avoid_collision(self):
        values=iter([1234567,7654321])
        old_random=admin.secrets.randbelow
        old_reserved=admin.reserved_ids
        admin.secrets.randbelow=lambda n:next(values)
        admin.reserved_ids=lambda:{"1234567"}
        try:self.assertEqual(admin.allocate_ids(1),["7654321"])
        finally:
            admin.secrets.randbelow=old_random
            admin.reserved_ids=old_reserved

    def test_catalog_atomic_write_and_stale_precondition(self):
        old_catalog=admin.CATALOG
        catalog=Path(self.tmp.name)/"catalog.json"
        initial=[{
            "id":"1234567","title":"Alt","character":"","category":"tiere",
            "age":"3-6","difficulty":"easy","language":"de",
            "thumb":"/media/1234567/thumb.webp","preview":"/media/1234567/preview.webp",
            "print":"/media/1234567/print.png","keep":"yes",
        }]
        catalog.write_text(json.dumps(initial,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        admin.CATALOG=catalog
        try:
            entries,sha=admin.load_catalog()
            entries[0]["title"]="Neu"
            new_sha=admin.write_catalog(entries,sha)
            saved,check_sha=admin.load_catalog()
            self.assertEqual(check_sha,new_sha)
            self.assertEqual(saved[0]["title"],"Neu")
            self.assertEqual(saved[0]["keep"],"yes")
            before=catalog.read_bytes()
            with self.assertRaises(admin.Stop):
                admin.write_catalog(saved,"0"*64)
            self.assertEqual(catalog.read_bytes(),before)
        finally:
            admin.CATALOG=old_catalog

    def test_catalog_activity_preview_projection(self):
        from copy import deepcopy
        entry = {"id":"6828876","title":"Die Zahl 2","category":"lernen","age":"3-6","difficulty":"easy",
                 "thumb":"/media/6828876/thumb.webp"}
        single = admin.catalog_view_entry(entry)
        self.assertNotIn("pages",single)
        self.assertNotIn("activity_preview_error",single)
        for count in (2,3,12):
            activity = dict(entry, pages=[{"preview":f"/media/6828876/preview-{i}.webp",
                                          "print":f"/media/6828876/print-{i}.png"} for i in range(1,count+1)])
            before = deepcopy(activity)
            self.assertEqual(admin.catalog_view_entry(activity)["pages"],[{"preview":p["preview"],"print":p["print"]} for p in activity["pages"]])
            self.assertEqual(activity,before)
        valid = deepcopy(activity["pages"][:3])
        bad = [None, [], valid[:1], valid*5, list(reversed(valid)), [valid[0],valid[0]],
               [valid[0],{"preview":"/media/1111111/preview-2.webp","print":"/media/6828876/print-2.png"}],
               [valid[0],{"preview":"/media/6828876/preview-2.webp"}],
               [valid[0],{"preview":"https://evil.invalid/x","print":"/media/6828876/print-2.png"}],
               [valid[0],{"preview":"/media/6828876/preview-2.webp","print":"/media/1111111/print-2.png"}]]
        for pages in bad:
            with self.subTest(pages=pages):
                view = admin.catalog_view_entry(dict(entry,pages=pages))
                self.assertIs(view["activity_preview_error"],True)
                self.assertNotIn("pages",view)
        self.assertTrue(admin.catalog_view_entry(dict(entry,id="cp-000001",pages=valid))["activity_preview_error"])

    def test_media_path_version_uses_literal_prefix_and_fixed_hash(self):
        for stem, extension in (('/media/0123456/preview-1', '.webp'),
                                ('/media/0123456/print-12', '.png'),
                                ('/media/0123456/thumb', '.webp')):
            version = 'a0' * 32
            self.assertEqual(admin.media_path_version(stem + extension, stem, extension), '')
            self.assertEqual(admin.media_path_version(stem + '-' + version + extension, stem, extension), version)
            for path in (None, 42, stem + extension + '\n', stem + '-' + 'A' * 64 + extension,
                         stem + '-' + 'a' * 63 + extension, stem + '-' + 'a' * 65 + extension,
                         stem + '-../' + extension, stem + '-' + version + extension + '?x=1',
                         stem.replace('0123456', '1234567') + extension, stem + '-' + version + '.jpg'):
                with self.subTest(path=path):
                    self.assertIsNone(admin.media_path_version(path, stem, extension))
        self.assertIsNone(admin.media_path_version('/media/1234567/thumb.webp', '/media/123456./thumb', '.webp'))

    def test_replacement_source_fixture(self):
        from contextlib import ExitStack
        import hashlib, struct, zlib
        def image(w, h):
            def chunk(kind, raw):
                return struct.pack('>I', len(raw)) + kind + raw + struct.pack('>I', zlib.crc32(kind + raw))
            return (admin.PNG_SIG + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0))
                    + chunk(b'IDAT', zlib.compress(bytes((w + 1) * h))) + chunk(b'IEND', b''))
        raw, master = image(1024, 1536), image(2480, 3508)
        root = Path(self.tmp.name)
        state, media, originals = [root / name for name in ('state', 'media', 'originals')]
        for path in (state, media, originals): path.mkdir()
        lock = state / '.lock'; lock.touch(mode=0o600)
        catalog = root / 'catalog.json'
        ident = '0123456'
        for path in (media / ident, originals / ident): path.mkdir()
        pages = [{'print': f'/media/{ident}/print-{i}.png', 'preview': f'/media/{ident}/preview-{i}.webp'} for i in range(1, 4)]
        for i, page in enumerate(pages, 1):
            (originals / ident / f'source-{i}.png').write_bytes(raw)
            for role, pointer in page.items():
                (media / ident / Path(pointer).name).write_bytes((role + str(i)).encode())
        entry = {'id': ident, 'pages': pages, **pages[0], 'thumb': f'/media/{ident}/thumb.webp', 'title': 'Unchanged'}
        catalog.write_text(json.dumps([entry])); before = catalog.read_bytes()
        sha = hashlib.sha256(before).hexdigest()
        dispatched, tool_calls = [], []
        def snapshot(entry, index):
            page = entry['pages'][index - 1]
            return {'old': {'master': admin.replacement_identity((originals / ident / f'source-{index}.png').read_bytes()),
                            **{role: admin.replacement_identity((media / ident / Path(page[role]).name).read_bytes()) for role in ('print', 'preview')}},
                    'categories_sha256': 'a' * 64, 'topics_sha256': 'b' * 64}
        def execute(manifest, path):
            self.assertEqual(admin.replacement_identity(path.read_bytes()), manifest['prepared'])
            dispatched.append(manifest)
            return 'VERIFIED'
        backend = SimpleNamespace(snapshot=snapshot, execute=execute)
        def pinned_tool(tool, args, uid, gid):
            self.assertEqual(tool, admin.PRINT_MASTER)
            tool_calls.append(args[0])
            if args[0] == 'prepare':
                self.assertEqual(Path(args[1]).read_bytes(), raw)
                Path(args[2]).write_bytes(master)
                Path(args[2]).chmod(0o644)
                return ''
            self.assertEqual(Path(args[1]).read_bytes(), master)
            return 'VALIDATE_PRINT=PASS'
        with ExitStack() as stack:
            for key, value in {'CONTENT':root, 'STATE':state, 'MEDIA':media, 'ORIGINALS':originals, 'CATALOG':catalog, 'PUBLISH_LOCK':lock}.items():
                stack.enter_context(patch.object(admin, key, value))
            stack.enter_context(patch.object(admin, 'active_job', return_value=None))
            stack.enter_context(patch.object(admin, 'archive_record_exists', return_value=False))
            stack.enter_context(patch.object(admin, 'owner_ids', return_value=(os.geteuid(), os.getegid())))
            stack.enter_context(patch.object(admin, 'run_tool', side_effect=pinned_tool))
            self.assertFalse(admin.replacement_available())
            with self.assertRaises(admin.ReplacementHTTP) as disabled: admin.require_replacement_backend()
            self.assertEqual(disabled.exception.status, 503)
            stack.enter_context(patch.object(admin, 'replacement_backend', return_value=backend))
            self.assertTrue(admin.replacement_available())
            for invalid in (b'not PNG', raw + b'x', raw[:-1], image(10, 10)):
                with self.assertRaises(admin.Stop): admin.prepare_replacement(backend, ident, 1, sha, invalid)
            with self.assertRaises(admin.ReplacementHTTP) as stale: admin.prepare_replacement(backend, ident, 2, '0' * 64, raw)
            self.assertEqual(stale.exception.status, 412)
            self.assertFalse(admin.replacement_root().exists())
            for index in (1, 2, 3):
                record = admin.prepare_replacement(backend, ident, index, sha, raw)
                token = record['request_id']; self.assertEqual(record['state'], 'PREPARED')
                directory, stored = admin.replacement_record(token)
                self.assertEqual(stat.S_IMODE((directory / 'prepared.png').stat().st_mode), 0o600)
                self.assertEqual(admin.replacement_prepared_bytes(directory, stored), master)
                self.assertEqual(admin.replacement_active()['request_id'], token)
                with self.assertRaises(admin.ReplacementHTTP) as busy: admin.prepare_replacement(backend, ident, index, sha, raw)
                self.assertEqual(busy.exception.status, 409)
                if index == 1:
                    self.assertEqual(admin.cancel_replacement(token)['state'], 'CANCELLED')
                    continue
                approve = {'activity_id': ident, 'page_index': index, 'prepared_sha256': record['prepared']['sha256']}
                with self.assertRaises(admin.Stop): admin.confirm_replacement(backend, token, sha, dict(approve, page_index=1))
                with self.assertRaises(admin.ReplacementHTTP) as stale: admin.confirm_replacement(backend, token, '0' * 64, approve)
                self.assertEqual(stale.exception.status, 412)
                self.assertEqual(admin.confirm_replacement(backend, token, sha, approve)['state'], 'VERIFIED')
                with self.assertRaises(admin.ReplacementHTTP) as replay: admin.confirm_replacement(backend, token, sha, approve)
                self.assertEqual(replay.exception.status, 409)
                self.assertIsNone(admin.replacement_active())
            self.assertEqual([x['page_index'] for x in dispatched], [2, 3])
            self.assertEqual(tool_calls, ['prepare', 'validate'] * 3)
            self.assertEqual(catalog.read_bytes(), before)
            # Current versioned paths must be exact per-slot hashes; no generic URL acceptance.
            for role in ('print', 'preview'):
                previous = Path(pages[1][role]); data = (media / ident / previous.name).read_bytes()
                name = previous.stem + '-' + hashlib.sha256(data).hexdigest() + previous.suffix
                (media / ident / name).write_bytes(data); pages[1][role] = f'/media/{ident}/{name}'
            catalog.write_text(json.dumps([entry])); sha = hashlib.sha256(catalog.read_bytes()).hexdigest()
            self.assertEqual(admin.catalog_view_entry(entry)['pages'][1], {'preview': pages[1]['preview'], 'print': pages[1]['print']})
            record = admin.prepare_replacement(backend, ident, 2, sha, raw)
            token = record['request_id']; directory, _ = admin.replacement_record(token)
            (directory / 'prepared.png').write_bytes(b'changed')
            approve = {'activity_id': ident, 'page_index': 2, 'prepared_sha256': record['prepared']['sha256']}
            with self.assertRaises(admin.ReplacementHTTP) as drift: admin.confirm_replacement(backend, token, sha, approve)
            self.assertEqual(drift.exception.status, 412)
            self.assertEqual(len(dispatched), 2)

    def test_replacement_prepared_inode_is_private_and_not_reused(self):
        root = Path(self.tmp.name) / 'prepared'
        root.mkdir(mode=0o700)
        page = root / 'prepared.png'
        sentinel = root / 'sentinel'
        with patch.object(admin, 'owner_ids', return_value=(os.geteuid(), os.getegid())):
            page.write_bytes(b'prepared')
            page.chmod(0o644)
            with self.assertRaises(admin.Stop):
                admin.private_prepared_png(root)
            self.assertEqual(admin.private_prepared_png(root, normalize=True), b'prepared')
            self.assertEqual(stat.S_IMODE(page.stat().st_mode), 0o600)
            self.assertEqual(admin.private_prepared_png(root), b'prepared')
            page.chmod(0o664)
            with self.assertRaises(admin.Stop):
                admin.private_prepared_png(root, normalize=True)
            self.assertEqual(stat.S_IMODE(page.stat().st_mode), 0o664)
            page.unlink()
            sentinel.write_bytes(b'sentinel')
            sentinel.chmod(0o644)
            for link in (lambda: os.link(sentinel, page), lambda: page.symlink_to(sentinel)):
                link()
                with self.assertRaises(admin.Stop):
                    admin.private_prepared_png(root, normalize=True)
                self.assertEqual(stat.S_IMODE(sentinel.stat().st_mode), 0o644)
                self.assertEqual(sentinel.read_bytes(), b'sentinel')
                page.unlink()

    def test_replacement_http_guards(self):
        def handler(method, headers):
            h = object.__new__(admin.Handler); h.path = '/api/catalog/replacement/0123456/1/prepare'
            h.headers = Message()
            for key, value in headers.items(): h.headers[key] = value
            h.rfile = BytesIO(b'never read'); replies = []
            h.send_error_json = lambda status, message: replies.append((status, message))
            getattr(h, method)()
            self.assertEqual(h.rfile.tell(), 0)
            return replies[0][0]
        marker = {'X-Ausmalwiese-Admin': '1', 'X-Ausmalwiese-CSRF': admin.CSRF_TOKEN}
        self.assertEqual(handler('do_POST', {}), 403)
        self.assertEqual(handler('do_POST', {'X-Ausmalwiese-Admin': '1'}), 403)
        self.assertEqual(handler('do_POST', dict(marker, **{'Sec-Fetch-Site': 'cross-site'})), 403)
        self.assertEqual(handler('do_POST', dict(marker, **{'Origin': 'https://evil.invalid'})), 403)
        self.assertEqual(handler('do_POST', marker), 503)
        self.assertEqual(handler('do_GET', {}), 403)
        self.assertEqual(handler('do_GET', marker), 503)

    def test_catalog_validators(self):
        self.assertEqual(admin.validate_catalog_id("cp-000001"),"cp-000001")
        self.assertEqual(admin.validate_catalog_id("1234567"),"1234567")
        self.assertEqual(admin.validate_age("3-6"),"3-6")
        self.assertEqual(admin.validate_difficulty("detailed"),"detailed")
        for bad in ("../x","ABC",""):
            with self.assertRaises(admin.Stop):admin.validate_catalog_id(bad)
        with self.assertRaises(admin.Stop):admin.validate_age("9-12")
        with self.assertRaises(admin.Stop):admin.validate_difficulty("hard")

    def test_archive_records_are_private_state_and_restorable_only_when_not_live(self):
        old_catalog,old_archive=admin.CATALOG,admin.ARCHIVE
        root=Path(self.tmp.name)
        catalog=root/"catalog.json";archive=root/"archive";archive.mkdir()
        catalog.write_text("[]\n",encoding="utf-8")
        admin.CATALOG,admin.ARCHIVE=catalog,archive
        entry={
            "id":"1234567","title":"Birne","category":"lernen","age":"3-6","difficulty":"easy",
            "language":"de","thumb":"/media/1234567/thumb.webp",
            "preview":"/media/1234567/preview.webp","print":"/media/1234567/print.png",
        }
        payload={
            "schema":"rozkalns.rpi5-main.coloring-pages-admin-archive.v1",
            "id":"1234567","state":"prepared","archived_at":123,"entry":entry,
        }
        try:
            admin.write_json_child(archive, "1234567.json", payload, trusted_root=archive)
            with patch.object(admin, "load_taxonomy", side_effect=AssertionError("archive read must not fetch public taxonomy")):
                records=admin.list_archive_records()
            self.assertEqual(len(records),1)
            self.assertEqual(records[0]["id"],"1234567")
            self.assertEqual(records[0]["entry"]["title"],"Birne")
            # Writes must continue to validate categories against live taxonomy.
            with patch.object(admin, "load_taxonomy", side_effect=admin.Stop("public taxonomy unavailable")):
                with self.assertRaisesRegex(admin.Stop, "public taxonomy unavailable"):
                    admin.validate_catalog_entry(entry)
            catalog.write_text(json.dumps([entry])+"\n",encoding="utf-8")
            self.assertEqual(admin.list_archive_records(),[])
            catalog.write_text("[]\n",encoding="utf-8")
            payload["state"]="restored";admin.write_json_child(archive, "1234567.json", payload, trusted_root=archive)
            self.assertEqual(admin.list_archive_records(),[])
        finally:
            admin.CATALOG,admin.ARCHIVE=old_catalog,old_archive

    def test_archive_identity_rejects_symlink_and_non_private_mode(self):
        old_archive=admin.ARCHIVE
        root=Path(self.tmp.name)/"archive-safety";root.mkdir()
        admin.ARCHIVE=root
        page_id="1234567"
        payload={
            "schema":"rozkalns.rpi5-main.coloring-pages-admin-archive.v1",
            "id":page_id,"state":"prepared","archived_at":123,
        }
        target=root/(page_id+".json")
        try:
            admin.write_json_child(root, page_id+".json", payload, trusted_root=root)
            target.chmod(0o644)
            with self.assertRaises(admin.Stop):
                admin.load_archive_identity(page_id)
            target.unlink()
            outside=Path(self.tmp.name)/"outside-archive.json"
            outside.write_text(json.dumps(payload),encoding="utf-8")
            target.symlink_to(outside)
            with self.assertRaises(admin.Stop):
                admin.load_archive_identity(page_id)
        finally:
            admin.ARCHIVE=old_archive

    def test_archive_record_exists_uses_safe_child_selection(self):
        old_archive=admin.ARCHIVE
        root=Path(self.tmp.name)/"archive-exists";root.mkdir()
        admin.ARCHIVE=root
        page_id="1234567"
        target=root/(page_id+".json")
        try:
            self.assertFalse(admin.archive_record_exists(page_id))
            target.write_text("{}\n",encoding="utf-8")
            self.assertTrue(admin.archive_record_exists(page_id))
            target.unlink()
            outside=Path(self.tmp.name)/"outside-archive-exists.json"
            outside.write_text("{}\n",encoding="utf-8")
            target.symlink_to(outside)
            with self.assertRaises(admin.Stop):
                admin.archive_record_exists(page_id)
        finally:
            admin.ARCHIVE=old_archive

    def test_write_json_child_confines_target_to_open_directory(self):
        root=Path(self.tmp.name)/"json-write-safety";root.mkdir()
        outside=Path(self.tmp.name)/"outside-write.json"
        outside.write_text('{"untouched":true}\n',encoding="utf-8")
        target=root/"state.json"
        target.symlink_to(outside)
        with self.assertRaises(admin.Stop):
            admin.write_json_child(root, "../escape.json", {"blocked":True}, trusted_root=root)
        admin.write_json_child(root, "state.json", {"ok":True}, trusted_root=root)
        self.assertEqual(json.loads(outside.read_text(encoding="utf-8")),{"untouched":True})
        self.assertFalse(target.is_symlink())
        self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
        self.assertEqual(admin.read_json_child(root, "state.json"),{"ok":True})
        symlink_root=Path(self.tmp.name)/"json-write-root-link"
        symlink_root.symlink_to(root,target_is_directory=True)
        with self.assertRaises(admin.Stop):
            admin.write_json_child(symlink_root, "state.json", {"blocked":True}, trusted_root=root)

    def test_deleted_tombstone_reserves_id_and_is_hidden_from_archive_list(self):
        old_catalog,old_archive=admin.CATALOG,admin.ARCHIVE
        root=Path(self.tmp.name)
        catalog=root/"catalog.json";archive=root/"archive";archive.mkdir()
        catalog.write_text("[]\n",encoding="utf-8")
        admin.CATALOG,admin.ARCHIVE=catalog,archive
        entry={
            "id":"1234567","title":"Birne","category":"lernen","age":"3-6","difficulty":"easy",
            "language":"de","thumb":"/media/1234567/thumb.webp",
            "preview":"/media/1234567/preview.webp","print":"/media/1234567/print.png",
        }
        payload={
            "schema":"rozkalns.rpi5-main.coloring-pages-admin-archive.v1",
            "id":"1234567","state":"deleted","archived_at":123,"deleted_at":124,"entry":entry,
        }
        try:
            admin.write_json_child(archive, "1234567.json", payload, trusted_root=archive)
            self.assertEqual(admin.list_archive_records(),[])
            self.assertEqual(admin.archive_reserved_ids(),{"1234567"})
            self.assertIn("1234567",admin.reserved_ids())
        finally:
            admin.CATALOG,admin.ARCHIVE=old_catalog,old_archive

    def test_permanent_delete_helpers_remove_only_exact_validated_id_paths(self):
        old_originals,old_media,old_inbox=admin.ORIGINALS,admin.MEDIA,admin.INBOX
        root=Path(self.tmp.name)
        originals=root/"originals";media=root/"media";inbox=root/"inbox"
        originals.mkdir();media.mkdir();inbox.mkdir()
        page_id="1234567"
        (originals/page_id).mkdir();(media/page_id).mkdir()
        (originals/page_id/"source.png").write_bytes(b"source")
        (media/page_id/"thumb.webp").write_bytes(b"thumb")
        (media/page_id/"preview.webp").write_bytes(b"preview")
        (media/page_id/"print.png").write_bytes(b"print")
        (inbox/(page_id+".png")).write_bytes(b"inbox")
        (media/"7654321").mkdir();(media/"7654321"/"keep.webp").write_bytes(b"keep")
        admin.ORIGINALS,admin.MEDIA,admin.INBOX=originals,media,inbox
        try:
            oi=admin.inspect_delete_directory(originals,page_id)
            mi=admin.inspect_delete_directory(media,page_id)
            ii=admin.inspect_delete_inbox(page_id)
            self.assertEqual(oi["file_count"],1)
            self.assertEqual(mi["file_count"],3)
            self.assertEqual(ii["file_count"],1)
            admin.delete_validated_directory(media,page_id,mi)
            admin.delete_validated_directory(originals,page_id,oi)
            admin.delete_validated_inbox(page_id,ii)
            self.assertFalse((media/page_id).exists())
            self.assertFalse((originals/page_id).exists())
            self.assertFalse((inbox/(page_id+".png")).exists())
            self.assertTrue((media/"7654321"/"keep.webp").is_file())
        finally:
            admin.ORIGINALS,admin.MEDIA,admin.INBOX=old_originals,old_media,old_inbox

    def test_path_components_are_normalized_before_filesystem_use(self):
        self.assertEqual(admin.validate_catalog_id("1234567"), "1234567")
        self.assertEqual(admin.validate_storage_token("a"*32), "a"*32)
        self.assertEqual(admin.validate_staged_page_name("page-001.png"), "page-001.png")
        for bad in ("../1234567", "1234567/../x", "/tmp/x", ".", ".."):
            with self.assertRaises(admin.Stop):
                admin.validate_catalog_id(bad)
        for bad in ("../" + "a"*32, "a"*31 + "/", "/tmp/token"):
            with self.assertRaises(admin.Stop):
                admin.validate_storage_token(bad)
        for bad in ("../page-001.png", "page-1.png", "page-001.png/extra", "/tmp/page-001.png"):
            with self.assertRaises(admin.Stop):
                admin.validate_staged_page_name(bad)

    def test_storage_child_selection_returns_only_existing_safe_entry(self):
        root=Path(self.tmp.name)/"storage-select";root.mkdir()
        token="a"*32
        (root/token).mkdir()
        selected=admin.select_existing_child(root,token,directory=True)
        self.assertIsNotNone(selected)
        self.assertEqual(selected[0],token)
        flags=os.O_RDONLY | getattr(os,"O_DIRECTORY",0) | getattr(os,"O_NOFOLLOW",0)
        root_fd=os.open(root,flags)
        try:
            selected_fd=admin.select_existing_child_fd(root_fd,token,directory=True)
            self.assertIsNotNone(selected_fd)
            self.assertEqual(selected_fd[0],token)
        finally:
            os.close(root_fd)
        self.assertIsNone(admin.select_existing_child(root,"b"*32,directory=True))
        outside=Path(self.tmp.name)/"outside-storage";outside.mkdir()
        (root/"link").symlink_to(outside,target_is_directory=True)
        with self.assertRaises(admin.Stop):
            admin.select_existing_child(root,"link",directory=True)

    def test_delete_inbox_rejects_tampered_inventory_name(self):
        old_inbox=admin.INBOX
        root=Path(self.tmp.name)/"inbox-tamper";root.mkdir()
        page_id="1234567"
        (root/(page_id+".png")).write_bytes(b"inbox")
        admin.INBOX=root
        try:
            inventory=admin.inspect_delete_inbox(page_id)
            inventory["name"]="../outside.png"
            with self.assertRaises(admin.Stop):
                admin.delete_validated_inbox(page_id,inventory)
            self.assertTrue((root/(page_id+".png")).is_file())
        finally:
            admin.INBOX=old_inbox

    def test_permanent_delete_rejects_same_size_inode_replacement(self):
        old_media=admin.MEDIA
        root=Path(self.tmp.name)/"media";root.mkdir()
        page_id="1234567";target=root/page_id;target.mkdir()
        victim=target/"thumb.webp";victim.write_bytes(b"same-size")
        admin.MEDIA=root
        try:
            inventory=admin.inspect_delete_directory(root,page_id)
            victim.unlink()
            victim.write_bytes(b"new-value")
            self.assertEqual(victim.stat().st_size,inventory["files"][0]["size"])
            with self.assertRaises(admin.Stop):
                admin.delete_validated_directory(root,page_id,inventory)
            self.assertTrue(victim.is_file())
        finally:
            admin.MEDIA=old_media

    def test_permanent_delete_preflight_rejects_symlink_or_nested_target(self):
        old_media=admin.MEDIA
        root=Path(self.tmp.name)/"media";root.mkdir()
        page_id="1234567";target=root/page_id;target.mkdir()
        outside=Path(self.tmp.name)/"outside";outside.write_bytes(b"x")
        (target/"link.webp").symlink_to(outside)
        admin.MEDIA=root
        try:
            with self.assertRaises(admin.Stop):
                admin.inspect_delete_directory(root,page_id)
            (target/"link.webp").unlink()
            (target/"nested").mkdir()
            with self.assertRaises(admin.Stop):
                admin.inspect_delete_directory(root,page_id)
        finally:
            admin.MEDIA=old_media

    def test_activity_events_are_bounded_and_sanitized(self):
        old_logs,old_file=admin.LOGS,admin.LOG_FILE
        logs=Path(self.tmp.name)/"activity";logs.mkdir()
        admin.LOGS=logs;admin.LOG_FILE=logs/"admin-publish.log"
        valid={
            "ts":"2026-10-22T04:00:00Z","level":"WARNING","event":"catalog_archive",
            "page_id":"1234567","action":"archive","archive_state":"archived",
            "catalog_sha256":"a"*64,
        }
        admin.LOG_FILE.write_text(json.dumps(valid)+"\n",encoding="utf-8")
        os.chmod(admin.LOG_FILE,0o600)
        try:
            events=admin.activity_events()
            self.assertEqual(len(events),1)
            self.assertEqual(events[0]["page_id"],"1234567")
            self.assertEqual(events[0]["action"],"archive")
            self.assertNotIn("catalog_sha256",events[0])
            invalid=dict(valid,title="secret title")
            admin.LOG_FILE.write_text(json.dumps(invalid)+"\n",encoding="utf-8")
            os.chmod(admin.LOG_FILE,0o600)
            with self.assertRaises(admin.Stop):admin.activity_events()
        finally:
            admin.LOGS,admin.LOG_FILE=old_logs,old_file

    def test_reconcile_interrupted_job_preserves_results(self):
        old_jobs,old_audit=admin.JOBS,admin.audit
        jobs=Path(self.tmp.name)/"jobs";jobs.mkdir()
        admin.JOBS=jobs;events=[]
        admin.audit=lambda event,**fields:events.append((event,fields))
        payload={
            "job_id":"a"*32,"upload_id":"b"*32,"status":"running",
            "steps":[{"label":"Import","status":"running","started_at":1}],
            "results":[{"id":"1234567","title":"P","status":"imported"}],
        }
        jobdir=jobs/("a"*32);jobdir.mkdir();admin.write_json_child(jobdir, "job.json", payload, trusted_root=jobs)
        try:
            self.assertEqual(admin.reconcile_interrupted_jobs(),1)
            saved=admin.read_json(jobdir/"job.json")
            self.assertEqual(saved["status"],"failed")
            self.assertTrue(saved["interrupted"])
            self.assertEqual(saved["error"],"publication interrupted by service restart")
            self.assertEqual(saved["results"],payload["results"])
            self.assertEqual(saved["steps"][0]["status"],"failed")
            self.assertEqual(events[0][0],"stale_job_reconciled")
            self.assertEqual(events[0][1]["partial_result_count"],1)
        finally:
            admin.JOBS,admin.audit=old_jobs,old_audit

    def test_active_job_returns_single_persisted_job(self):
        old_jobs=admin.JOBS
        jobs=Path(self.tmp.name)/"active";jobs.mkdir()
        admin.JOBS=jobs
        payload={"job_id":"c"*32,"status":"queued"}
        jobdir=jobs/("c"*32);jobdir.mkdir();admin.write_json_child(jobdir, "job.json", payload, trusted_root=jobs)
        try:self.assertEqual(admin.active_job()["job_id"],"c"*32)
        finally:admin.JOBS=old_jobs

    def test_log_prune_is_age_bounded_and_allowlisted(self):
        old_logs,old_file=admin.LOGS,admin.LOG_FILE
        logs=Path(self.tmp.name)/"logs";logs.mkdir()
        admin.LOGS=logs;admin.LOG_FILE=logs/"admin-publish.log"
        old=logs/"admin-publish.log.2026-10-01";old.write_text("x")
        unrelated=logs/"keep-me.txt";unrelated.write_text("x")
        now=10_000_000
        os.utime(old,(now-admin.LOG_RETENTION_SECONDS-1,now-admin.LOG_RETENTION_SECONDS-1))
        os.utime(unrelated,(1,1))
        try:
            self.assertEqual(admin.prune_logs(now=now),1)
            self.assertFalse(old.exists())
            self.assertTrue(unrelated.exists())
        finally:
            admin.LOGS,admin.LOG_FILE=old_logs,old_file

    def test_logging_initialization_is_private_and_daily(self):
        old_logs,old_file,old_owner=admin.LOGS,admin.LOG_FILE,admin.owner_ids
        logs=Path(self.tmp.name)/"private-logs";logs.mkdir()
        admin.LOGS=logs;admin.LOG_FILE=logs/"admin-publish.log"
        admin.owner_ids=lambda:(os.getuid(),os.getgid())
        try:
            admin.init_logging()
            self.assertEqual(stat.S_IMODE(admin.LOG_FILE.stat().st_mode),0o600)
            self.assertEqual(len(admin.LOGGER.handlers),1)
            handler=admin.LOGGER.handlers[0]
            self.assertIsInstance(handler,admin.StrictTimedRotatingFileHandler)
            self.assertEqual(handler.backupCount,7)
            self.assertTrue(handler.utc)
            self.assertTrue({"headers","cookies","token","credentials","environment","stdout","stderr"}.isdisjoint(admin.LOG_ALLOWED_FIELDS))
        finally:
            for handler in list(admin.LOGGER.handlers):
                handler.close();admin.LOGGER.removeHandler(handler)
            admin.LOGS,admin.LOG_FILE,admin.owner_ids=old_logs,old_file,old_owner
    def test_source_contract(self):
        source=MODULE.read_text()
        self.assertNotIn("extractall(",source);self.assertNotIn('"0.0.0.0"',source);self.assertNotIn("rclone",source.lower())
        self.assertIn('HOST = "127.0.0.1"',source);self.assertIn("PUBLISH_LOCK",source)
        self.assertIn("ghcr.io/rozkalnsandris/coloring-pages@sha256:d5546fac6922c3b01645f59d8c7d0658cbbcbe1a4eac3ccdd629621da863777c",source)
        self.assertIn("VALIDATE_PRINT=PASS",source);self.assertIn("detail.html?id=",source)
        prepare=source.index('run_tool(PRINT_MASTER, ["prepare"')
        validate=source.index('run_tool(PRINT_MASTER, ["validate"')
        allocate=source.index("ids = allocate_ids")
        importer=source.index("output = run_tool(IMPORTER")
        self.assertLess(prepare,validate)
        self.assertLess(validate,allocate)
        self.assertLess(allocate,importer)
        self.assertIn('/assets/fonts/baloo2-latin-vf-26fb4610d4bc976d.woff2',source)
        self.assertIn('/assets/fonts/nunito-latin-vf-ba344451eab25b21.woff2',source)
        self.assertIn('path == "/api/catalog"',source)
        self.assertIn('path == "/api/catalog/edit"',source)
        self.assertIn('path == "/api/catalog/archive"',source)
        self.assertIn('path == "/api/catalog/delete"',source)
        self.assertIn('path == "/api/catalog/restore"',source)
        self.assertIn('path == "/api/archive/delete"',source)
        self.assertIn('path == "/api/archive"',source)
        self.assertIn('path == "/api/activity"',source)
        self.assertNotIn('path == "/api/catalog/unpublish"',source)
        self.assertIn('"state": "prepared"',source)
        self.assertIn('state="restored"',source)
        self.assertIn('state="delete-prepared"',source)
        self.assertIn('state="deleted"',source)
        self.assertIn('DELETE_CONFIRM = "DELETE"',source)
        self.assertIn('delete_validated_directory(MEDIA, page_id, media_inventory)',source)
        self.assertIn('delete_validated_directory(ORIGINALS, page_id, original_inventory)',source)
        self.assertIn('delete_validated_inbox_files(page_id, inbox_files)',source)
        self.assertIn('used = reserved_ids()',source)
        self.assertIn('MAX_ACTIVITY_EVENTS = 200',source)
        self.assertIn('"X-Ausmalwiese-CSRF"',source)
        self.assertIn('self.headers.get("If-Match")',source)
        self.assertIn('self.send_error_json(412',source)
        self.assertIn('os.replace(temp, CATALOG)',source)
        self.assertIn('with acquire_catalog_lock():',source)
        self.assertNotIn('shutil.rmtree(MEDIA',source)
        self.assertNotIn('shutil.rmtree(ORIGINALS',source)
        self.assertNotIn('shutil.rmtree(INBOX',source)

class MultiPageTests(unittest.TestCase):
    def fixture(self, count):
        import hashlib
        files = [{"index": i, "staged_name": f"page-{i:03d}.png", "source_name": f"zahl-{i}.png",
                  "sha256": hashlib.sha256(str(i).encode()).hexdigest(), "size_bytes": len(str(i))}
                 for i in range(1, count + 1)]
        return {"files": files, "count": count}, [
            {key: item[key] for key in ("index", "sha256", "size_bytes")} for item in files]

    def test_order_count_title_and_exact_identity(self):
        for count in (2, 3, 12):
            upload, order = self.fixture(count)
            pages, titles = admin.validate_multi_page_selection(upload, order[::-1], [" Die Zahl 3 "])
            self.assertEqual([x["index"] for x in pages], list(range(count, 0, -1)))
            self.assertEqual(titles, ["Die Zahl 3"])
        for count in (1, 13):
            upload, order = self.fixture(count)
            with self.assertRaises(admin.Stop):
                admin.validate_multi_page_selection(upload, order, ["Titel"])
        upload, order = self.fixture(3)
        for invalid in (order[:2], [order[0], order[0], order[2]],
                        [dict(order[0], index=True), *order[1:]],
                        [dict(order[0], index=4), *order[1:]],
                        [dict(order[0], sha256="0"*64), *order[1:]],
                        [dict(order[0], size_bytes=True), *order[1:]],
                        [dict(order[0], path="other"), *order[1:]]):
            with self.assertRaises(admin.Stop):
                admin.validate_multi_page_selection(upload, invalid, ["Titel"])
        for titles in ([], [""], ["a", "b"], [2]):
            with self.assertRaises(admin.Stop):
                admin.validate_multi_page_selection(upload, order, titles)

    def test_catalog_order_and_taxonomy_are_exact(self):
        result = {"id": "1234567", "title": "Die Zahl 3", "page_count": 3,
                  "categories": ["lernen"], "topics": []}
        entry = admin.expected_activity_entry(result)
        self.assertEqual(entry["pages"], [
            {"preview": f"/media/1234567/preview-{i}.webp", "print": f"/media/1234567/print-{i}.png"}
            for i in (1, 2, 3)])
        admin.verify_activity_entry([entry], result)
        for bad in (dict(entry, pages=entry["pages"][::-1]), dict(entry, topics=["bad"]),
                    dict(entry, preview="bad"), dict(entry, category="tiere")):
            with self.assertRaises(admin.Stop):
                admin.verify_activity_entry([bad], result)
        with self.assertRaises(admin.Stop):
            admin.verify_activity_entry([entry, entry], result)

    def test_staged_bytes_and_capability_fail_closed(self):
        upload, order = self.fixture(3)
        pages, _ = admin.validate_multi_page_selection(upload, order, ["Titel"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pages").mkdir()
            for item in pages:
                (root / "pages" / item["staged_name"]).write_bytes(str(item["index"]).encode())
            admin.verify_staged_activity(root, pages)
            (root / "pages" / pages[1]["staged_name"]).write_bytes(b"X")
            with self.assertRaises(admin.Stop):
                admin.verify_staged_activity(root, pages)
        with patch.object(admin, "docker_prefix", return_value=["docker", "run"]), \
             patch.object(admin.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="source [source ...] --id")):
            admin.require_multi_page_capability(1, 1)
        with patch.object(admin, "docker_prefix", return_value=["docker", "run"]), \
             patch.object(admin.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="source --id")):
            with self.assertRaises(admin.Stop):
                admin.require_multi_page_capability(1, 1)

    def test_single_groups_remain_independent(self):
        upload, _ = self.fixture(3)
        groups = admin.import_groups(upload["files"], ["A", "B", "C"], ["1234567", "2345678", "3456789"],
                                     [{"sha256": x["sha256"], "size_bytes": x["size_bytes"]} for x in upload["files"]], False)
        self.assertEqual([len(g[0]) for g in groups], [1, 1, 1])
        self.assertEqual(admin.activity_inbox_paths("1234567", 1), [admin.INBOX / "1234567.png"])

    def exercise_worker(self, failure=None):
        from contextlib import ExitStack
        import shutil
        upload, order = self.fixture(3)
        order = [order[2], order[0], order[1]]
        job_id, upload_id = "a"*32, "b"*32
        job = {"job_id": job_id, "upload_id": upload_id, "mode": "multi-page",
               "page_order": order, "titles": ["Die Zahl 3"], "category": "lernen",
               "categories": ["lernen"], "topic": "", "topics": [],
               "taxonomy_sha256": "version", "category_topic_links_sha256": None,
               "status": "queued", "steps": [], "results": []}
        published = []
        calls = []
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            root = Path(tmp)
            jobs, inbox, originals, uploads = [root / x for x in ("jobs", "inbox", "originals", "uploads")]
            for directory in (jobs, inbox, originals, uploads):
                directory.mkdir()
            (jobs / job_id).mkdir()
            upload_dir = uploads / upload_id
            (upload_dir / "pages").mkdir(parents=True)
            for item in upload["files"]:
                (upload_dir / "pages" / item["staged_name"]).write_bytes(str(item["index"]).encode())
            lock = root / "lock"
            lock.touch(mode=0o600)
            def update(_job_id, mutate):
                mutate(job)
                return job
            def run(tool, args, uid, gid, **kw):
                calls.append((tool, list(args)))
                if tool == admin.PRINT_MASTER:
                    if args[0] == "prepare":
                        shutil.copyfile(args[1], args[2])
                        return ""
                    if failure == "validation" and kw["page_index"] == 2:
                        return "VALIDATE_PRINT=FAIL"
                    return "VALIDATE_PRINT=PASS"
                self.assertEqual(tool, admin.IMPORTER)
                self.assertEqual([Path(p).name for p in args[:3]],
                                 ["1234567-1.png", "1234567-2.png", "1234567-3.png"])
                self.assertEqual([Path(p).read_bytes() for p in args[:3]], [b"3", b"1", b"2"])
                self.assertEqual(args[3:7], ["--id", "1234567", "--title", "Die Zahl 3"])
                if failure == "import":
                    return "ambiguous"
                target = originals / "1234567"
                target.mkdir()
                for index, path in enumerate(args[:3], 1):
                    shutil.copyfile(path, target / f"source-{index}.png")
                published.append(admin.expected_activity_entry(job["planned_activity"]))
                return "IMPORTED=1234567 PAGES=3"
            patches = {
                "JOBS": jobs, "UPLOADS": uploads, "INBOX": inbox, "ORIGINALS": originals,
                "MEDIA": root / "media", "PUBLISH_LOCK": lock
            }
            for key, value in patches.items():
                stack.enter_context(patch.object(admin, key, value))
            mocks = {
                "read_json": {"side_effect": lambda p: job if p.name == "job.json" else upload},
                "existing_storage_dir": {"return_value": upload_dir}, "owner_ids": {"return_value": (os.geteuid(), os.getegid())},
                "load_taxonomy": {"return_value": {"version": "changed" if failure == "taxonomy" else "version"}},
                "validated_categories": {"return_value": ["lernen"]}, "validated_topics": {"return_value": []},
                "validate_linked_topics": {"return_value": None}, "require_category_capability": {},
                "require_multi_category_capability": {}, "require_multi_topic_capability": {},
                "require_multi_page_capability": {}, "audit": {}, "set_step": {},
                "update_job": {"side_effect": update}, "run_tool": {"side_effect": run},
                "allocate_ids": {"return_value": ["1234567"]}, "reserved_ids": {"return_value": set()},
                "load_catalog": {"side_effect": lambda: (published, "digest")},
                "sitemap_best_effort": {"return_value": ("skipped", None)},
                "verify_public": {"return_value": "https://ausmalwiese.de/detail.html?id=1234567"},
            }
            active = {name: stack.enter_context(patch.object(admin, name, **options)) for name, options in mocks.items()}
            admin.run_job(job_id)
            if failure in ("validation", "taxonomy"):
                self.assertEqual(job["status"], "failed")
                active["allocate_ids"].assert_not_called()
                self.assertFalse(any(tool == admin.IMPORTER for tool, _ in calls))
                self.assertEqual(list(inbox.iterdir()), [])
            elif failure == "import":
                self.assertEqual(job["status"], "failed")
                self.assertEqual(job["planned_activity"]["id"], "1234567")
                self.assertEqual(len([1 for tool, _ in calls if tool == admin.IMPORTER]), 1)
                active["verify_public"].assert_not_called()
            else:
                self.assertEqual(job["status"], "published", job.get("error"))
                active["allocate_ids"].assert_called_once_with(1)
                self.assertEqual(len(job["results"]), 1)
                result = job["results"][0]
                self.assertEqual(result["id"], "1234567")
                self.assertEqual(result["page_count"], 3)
                self.assertEqual([p["source_index"] for p in result["pages"]], [3, 1, 2])
                self.assertEqual(result["url"], "https://ausmalwiese.de/detail.html?id=1234567")
                self.assertEqual(len([1 for tool, _ in calls if tool == admin.IMPORTER]), 1)
                active["verify_public"].assert_called_once()

    def test_worker_one_id_one_import_and_one_result(self):
        self.exercise_worker()

    def test_worker_stops_on_validation_taxonomy_or_ambiguous_import(self):
        for failure in ("validation", "taxonomy", "import"):
            with self.subTest(failure=failure):
                self.exercise_worker(failure)

    def test_public_verification_all_indexed_derivatives_and_catalog(self):
        result = {"id": "1234567", "title": "Die Zahl 3", "page_count": 3,
                  "categories": ["lernen"], "topics": []}
        entry = admin.expected_activity_entry(result)
        class Response(BytesIO):
            def getcode(self):
                return 200
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp)
            target = media / result["id"]
            target.mkdir()
            for name in ["thumb.webp", *[f"{kind}-{i}.{ext}" for i in (1, 2, 3)
                                        for kind, ext in (("preview", "webp"), ("print", "png"))]]:
                (target / name).write_bytes(b"synthetic")
            urls = []
            def fetch(request, **_kw):
                urls.append(request.full_url)
                return Response(json.dumps([entry]).encode() if request.full_url.endswith("/catalog.json") else b"x")
            with patch.object(admin, "MEDIA", media), patch.object(admin, "urlopen", side_effect=fetch):
                self.assertEqual(admin.verify_public(result["id"], result),
                                 "https://ausmalwiese.de/detail.html?id=1234567")
                self.assertEqual(len(urls), 9)
                self.assertIn("https://ausmalwiese.de/media/1234567/print-3.png", urls)
                entry["pages"].reverse()
                with self.assertRaises(admin.Stop):
                    admin.verify_public(result["id"], result)

    def test_prior_activity_job_does_not_dispatch_second_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            jobs = Path(tmp)
            first = jobs / ("a"*32)
            first.mkdir()
            record = {"mode": "multi-page", "upload_id": "b"*32, "status": "published"}
            (first / "job.json").write_text(json.dumps(record))
            with patch.object(admin, "JOBS", jobs):
                self.assertEqual(admin.prior_multi_page_job("b"*32), record)
                self.assertIsNone(admin.prior_multi_page_job("c"*32))
                second = jobs / ("d"*32)
                second.mkdir()
                (second / "job.json").write_text(json.dumps(record))
                with self.assertRaises(admin.Stop):
                    admin.prior_multi_page_job("b"*32)

    def test_contract_retains_pin_and_delete_guard(self):
        c = json.loads((ROOT / "ops/contracts/coloring-pages-admin-publish-v1.json").read_text())
        multi = c["publication"]["multi_page_activity"]
        self.assertEqual((multi["min_pages"], multi["max_pages"]), (2, 12))
        self.assertFalse(multi["image_pin_changed"])
        src = MODULE.read_text()
        # Owner decision 2026-12-27: indexed multi-page inbox files are
        # part of permanent deletion; the preflight inventory must run
        # before the delete-prepared state is persisted.
        guard = src.index("inspect_delete_inbox_files(page_id)")
        self.assertLess(guard, src.index('state="delete-prepared"', guard))
        self.assertNotIn("multi-page permanent deletion requires reviewed indexed inbox support", src)
        self.assertIn('prior_multi_page_job(upload_id) if multi_page else None', src)


class StaticTests(unittest.TestCase):
    def test_analytics_renderer(self):
        subprocess.run(["node", str(ROOT/"tests/test-coloring-pages-admin-analytics.cjs")], check=True, timeout=30)

    def test_analytics_adapter_bounds_and_schema(self):
        class Response(BytesIO):
            status=200
            headers=Message()
        Response.headers["Content-Type"]="application/json"
        payload={"pages":[],"totals":{"print_count":0}}
        with patch.object(admin,"build_opener") as opener:
            opener.return_value.open.return_value=Response(json.dumps(payload).encode())
            self.assertEqual(admin.analytics_snapshot("/api/analytics/overview"),payload)
            request=opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url,"https://ausmalwiese.de/api/stats/overview")
            self.assertEqual(request.get_method(),"GET")
            self.assertEqual(dict(request.header_items()),{"Accept":"application/json","User-agent":"Ausmalwiese-Admin/1.0"})
            self.assertEqual(opener.return_value.open.call_args.kwargs,{"timeout":10})
            for body in [b"[]",b"not json",b'{"error":"unavailable"}',b" "*(admin.MAX_ANALYTICS_BYTES+1)]:
                opener.return_value.open.return_value=Response(body)
                with self.assertRaisesRegex(admin.AnalyticsUnavailable,"^analytics temporarily unavailable$"):
                    admin.analytics_snapshot("/api/analytics/overview")
            opener.return_value.open.side_effect=TimeoutError("private upstream detail")
            with self.assertRaisesRegex(admin.AnalyticsUnavailable,"^analytics temporarily unavailable$"):
                admin.analytics_snapshot("/api/analytics/overview")
        census={"today":{"period_key":"2026-12-30","unique":5},"week":{"period_key":"2026-W53","unique":9},"month":{"period_key":"2026-12","unique":12},"daily":[{"period_key":"2026-12-30","unique":5}]}
        with patch.object(admin,"build_opener") as opener:
            opener.return_value.open.return_value=Response(json.dumps(census).encode())
            self.assertEqual(admin.analytics_snapshot("/api/analytics/uniques"),census)
            self.assertEqual(opener.return_value.open.call_args.args[0].full_url,"https://ausmalwiese.de/api/uniques")
            for bad in [
                {"today":{"period_key":"2026-12-30","unique":-1},"week":{"period_key":"2026-W53","unique":9},"month":{"period_key":"2026-12","unique":12},"daily":[]},
                {"today":{"period_key":"2026-12-30","unique":True},"week":{"period_key":"2026-W53","unique":9},"month":{"period_key":"2026-12","unique":12},"daily":[]},
                {"today":{"period_key":"2026-12-30","unique":5},"week":{"period_key":"2026-W53","unique":9},"month":{"period_key":"2026-12","unique":12},"daily":[{"period_key":"2026-12-30","unique":"5"}]},
                {"today":{"period_key":"2026-12-30","unique":5}},
            ]:
                opener.return_value.open.return_value=Response(json.dumps(bad).encode())
                with self.assertRaisesRegex(admin.AnalyticsUnavailable,"^analytics temporarily unavailable$"):
                    admin.analytics_snapshot("/api/analytics/uniques")
        self.assertIsNone(admin.NoAnalyticsRedirect().redirect_request(None,None,302,"",{},"https://other.example/"))

    def test_analytics_routes_reject_unbounded_inputs(self):
        handler=object.__new__(admin.Handler)
        replies=[]
        handler.send_json=lambda status,payload:replies.append((status,payload))
        handler.send_error_json=handler.send_json
        with patch.object(admin,"analytics_snapshot",return_value={"pages":[],"totals":{}}) as upstream:
            for path in ["/api/analytics/traffic?days=365","/api/analytics/overview?url=https://other.example","/api/analytics/visit","/api/analytics/campaigns?days=7&days=30","/api/analytics/%6fverview"]:
                handler.path=path;handler.do_GET();self.assertEqual(replies[-1][0],404)
            upstream.assert_not_called()
            for path in admin.ANALYTICS_PATHS:
                handler.path=path;handler.do_GET();self.assertEqual(replies[-1][0],200)
                upstream.assert_called_with(path)
            upstream.side_effect=admin.AnalyticsUnavailable()
            handler.path="/api/analytics/overview";handler.do_GET()
            self.assertEqual(replies[-1],(502,"analytics temporarily unavailable"))
        with patch.object(admin,"build_opener") as opener:
            for path in ["https://evil.example", "/api/analytics/traffic?days=999"]:
                with self.assertRaises(ValueError):admin.analytics_snapshot(path)
            opener.assert_not_called()
        installer=(ROOT/"scripts/install-coloring-pages-admin-publish-v1.sh").read_text()
        self.assertLess(installer.index("/api/analytics/capabilities"),installer.index('install -o root -g root -m 0644'))
        self.assertIn('p.get("origin_report_version") == 3',installer)

    def test_latvian_font_faces_and_routes(self):
        html=(ROOT/"ops/admin/coloring-pages/index.html").read_text()
        faces=re.findall(r"@font-face\{([^}]+)\}",html)
        for family in ("Baloo 2","Nunito"):
            extended=[f for f in faces if f'font-family:"{family}"' in f and "latin-ext" in f]
            self.assertEqual(len(extended),1)
            face=extended[0]
            ranges=re.search(r"unicode-range:([^;]+)",face).group(1)
            covered=set()
            for value in ranges.split(","):
                bounds=value.removeprefix("U+").split("-")
                covered.update(range(int(bounds[0],16),int(bounds[-1],16)+1))
            self.assertTrue(set(map(ord,"ĀāČčĒēĢģĪīĶķĻļŅņŠšŪūŽž")) <= covered)
            url=re.search(r'url\("([^"]+)"\)',face).group(1)
            self.assertTrue(url.startswith("/assets/fonts/"))
            served=[]
            handler=SimpleNamespace(path=url,static=lambda *args:served.append(args))
            admin.Handler.do_GET(handler)
            self.assertEqual(served,[(url.removeprefix("/assets/"),"font/woff2")])

    def test_extended_fonts_verified_before_ui_write_and_full_install(self):
        installer=(ROOT/"scripts/install-coloring-pages-admin-publish-v1.sh").read_text()
        ui=installer.split('if [[ "$MODE" == "ui-only" ]]; then')[1].split('exit 0')[0]
        full=installer.split('BALOO_TMP="$(mktemp)"')[1]
        for key in ("BALOO_EXT","NUNITO_EXT"):
            self.assertLess(ui.index(f'/assets/fonts/${key}_NAME'),ui.index("  install "))
            self.assertLess(full.index(f'{key}_FONT_HASH_MISMATCH'),full.index("\ninstall "))
            self.assertIn(f'"${key}_TMP" "/usr/local/share/coloring-pages-admin/fonts/${key}_NAME"',full)
            self.assertGreater(full.rindex(f'/assets/fonts/${key}_NAME'),full.index('systemctl restart'))

    def test_category_topic_installer_preflight_is_fail_closed(self):
        installer = (ROOT/"scripts/install-coloring-pages-admin-publish-v1.sh").read_text()
        ui = installer.split('if [[ "$MODE" == "ui-only" ]]; then')[1].split("exit 0")[0]
        full = installer.split("test -f \"$PUBLISH_LOCK\"")[0]
        self.assertIn("/api/category-topics/manage", ui)
        self.assertLess(ui.index("/api/category-topics/manage"), ui.index("install -o root"))
        self.assertIn("CATEGORY_TOPIC_LINKS_OWNER_SEED_REQUIRED", full)
        self.assertIn("CATEGORY_TOPIC_LINKS_UNSAFE_IDENTITY", full)
        self.assertIn("CATEGORY_TOPIC_LINKS_INVALID_SEED", full)
        self.assertIn("os.O_NOFOLLOW", full)
        self.assertIn("data[\"schema\"] == \"rozkalns.rpi5-main.category-topic-links.v1\"", full)
        self.assertLess(installer.index("CATEGORY_TOPIC_LINKS_OWNER_SEED_REQUIRED"),
                        installer.index('BALOO_TMP="$(mktemp)"'))

    def test_navigation_behavior(self):
        subprocess.run(["node", str(ROOT/"tests/test-coloring-pages-admin-navigation.cjs")], check=True, timeout=30)

    def test_category_topic_public_projection_1464(self):
        subprocess.run(
            ["python3", str(ROOT/"tests/test-ausmalwiese-category-topic-public-projection-1464.py")],
            check=True, timeout=30,
        )

    def test_assets_and_contract(self):
        html=(ROOT/"ops/admin/coloring-pages/index.html").read_text()
        self.assertIn("Publishing and catalog",html);self.assertIn("Choose categories",html)
        self.assertIn('<html lang="en">',html);self.assertIn("--blue:#1474d4",html)
        self.assertIn('class="site-header"',html)
        self.assertIn('class="admin-hero"',html)
        self.assertIn('class="container workflow-grid"',html)
        self.assertIn("--container:1340px",html)
        self.assertNotIn("<aside",html)
        self.assertIn('font-family:"Baloo 2"',html);self.assertIn('font-family:"Nunito"',html)
        self.assertIn(".admin-hero h1{margin:5px 0 2px;font-family:var(--font-display)",html)
        self.assertIn(".panel-title h2{margin:0;font-family:var(--font-display)",html)
        self.assertIn(".process h3{margin:0 0 8px;font-family:var(--font-body)",html)
        self.assertIn(".success h3{margin:0;color:#1a753b;font-family:var(--font-body)",html)
        self.assertIn(".brand{display:inline-flex;align-items:center;gap:10px;justify-self:start;color:var(--text);text-decoration:none;font-family:var(--font-display)",html)
        self.assertEqual(html.split("<main ")[0].count("<nav "),1)
        self.assertIn('id="primaryNav"',html)
        self.assertIn('aria-controls="primaryNav"',html)
        self.assertNotIn('class="section-nav"',html)
        self.assertNotIn('data-nav="topics"',html)
        self.assertNotIn('data-page="topics"',html)
        self.assertIn('id="managedTopicsPanel"',html)
        self.assertIn('id="managedTopicsHeading" tabindex="-1"',html)
        self.assertIn('async function refreshTaxonomyManagers()',html)
        self.assertIn('legacyTopics=next==="topics"',html)
        self.assertNotIn('>Admin</a>',html)
        self.assertIn(".skip-link:focus-visible{transform:translateY(0)}",html)
        self.assertNotIn(".skip-link:focus{transform:translateY(0)}",html)
        self.assertIn('href="#stats" data-nav="stats"',html)
        self.assertIn('href="#traffic" data-nav="traffic"',html)
        self.assertNotIn('href="https://ausmalwiese.de/stats.html"',html)
        self.assertNotIn('href="https://ausmalwiese.de/traffic.html"',html)
        self.assertIn("/assets/fonts/baloo2-latin-vf-26fb4610d4bc976d.woff2",html)
        self.assertIn("/assets/fonts/nunito-latin-vf-ba344451eab25b21.woff2",html)
        installer=(ROOT/"scripts/install-coloring-pages-admin-publish-v1.sh").read_text()
        deploy_wrapper=(ROOT/"scripts/deploy-ausmalwiese-admin-v1.py").read_text()
        self.assertIn("export GIT_OPTIONAL_LOCKS=0",installer)
        self.assertIn('"GIT_OPTIONAL_LOCKS": "0"',deploy_wrapper)
        self.assertIn("26fb4610d4bc976d2584ca15e66c11465dbc1f267a10dca668fcb3080dfe59c1",installer)
        self.assertIn("ba344451eab25b217a165363b1982048a5e5830a0daf36577973955a04cac793",installer)
        self.assertIn('MODE="${3:-full}"',installer)
        self.assertIn("OWNER-AUTHORIZED-AUSMALWIESE-ADMIN-UI-UPDATE",installer)
        self.assertIn("ACTIVE_PUBLICATION_REFUSES_ADMIN_UPDATE",installer)
        self.assertIn("ADMIN_ACTIVE_JOB_CHECK_FAILED",installer)
        self.assertIn("http://127.0.0.1:8765/api/jobs/active",installer)
        self.assertIn('[[ "$ACTIVE_STATE" == "idle" ]]',installer)
        self.assertIn('flock -n 9',installer)
        guard=installer.index("http://127.0.0.1:8765/api/jobs/active")
        binary_install=installer.index('install -o root -g root -m 0755 "$REPO/ops/bin/coloring-pages-admin-publish"')
        self.assertLess(guard,binary_install)
        ui_mode=installer.index('if [[ "$MODE" == "ui-only" ]]; then')
        ui_pass=installer.index('AUSMALWIESE_ADMIN_UI_UPDATE=PASS')
        daemon_reload=installer.index("systemctl daemon-reload")
        restart=installer.index('systemctl restart "$SERVICE"')
        self.assertLess(ui_mode,ui_pass)
        self.assertLess(ui_pass,daemon_reload)
        self.assertLess(ui_pass,restart)
        self.assertIn("READINESS_ATTEMPTS=10",installer)
        self.assertIn("READINESS_CURL_SECONDS=0.25",installer)
        self.assertIn("READINESS_INTERVAL_SECONDS=0.25",installer)
        self.assertIn("ADMIN_SERVICE_HTTP_NOT_READY",installer)
        self.assertEqual(installer.count('systemctl restart "$SERVICE"'),1)
        lifecycle=installer.index('systemctl restart "$SERVICE"')
        post_is_active=installer.index('systemctl is-active --quiet "$SERVICE"',lifecycle)
        readiness_loop=installer.index('for ((attempt=1; attempt<=READINESS_ATTEMPTS; attempt++)); do',post_is_active)
        font_verify=installer.index('http://127.0.0.1:8765/assets/fonts/$BALOO_NAME',readiness_loop)
        self.assertLess(lifecycle,post_is_active)
        self.assertLess(post_is_active,readiness_loop)
        self.assertLess(readiness_loop,font_verify)
        self.assertIn('sleep "$READINESS_INTERVAL_SECONDS"',installer)
        self.assertIn('--connect-timeout "$READINESS_CURL_SECONDS"',installer)
        self.assertIn('--max-time "$READINESS_CURL_SECONDS"',installer)
        self.assertIn("/api/uploads",html);self.assertIn("/api/jobs",html)
        self.assertIn("sessionStorage.setItem",html)
        self.assertIn('"/api/jobs/active"',html)
        self.assertIn("restoreActiveJob()",html)
        self.assertIn("scheduleRefresh(Math.min(10000",html)
        self.assertNotIn("clearInterval(poll)",html)
        self.assertIn("Partially complete — processed pages",html)
        self.assertIn('id="catalog-manager"',html)
        self.assertIn('id="catalogSearch"',html)
        self.assertIn('id="editDialog"',html)
        self.assertIn('"/api/catalog/edit"',html)
        self.assertIn('"/api/catalog/delete"',html)
        self.assertIn('"/api/catalog/restore"',html)
        self.assertIn('"/api/archive/delete"',html)
        self.assertIn('"/api/archive"',html)
        self.assertIn('"/api/activity"',html)
        self.assertNotIn('"/api/catalog/unpublish"',html)
        self.assertIn('id="archiveGrid"',html)
        self.assertIn('id="activityList"',html)
        self.assertIn("Delete permanently",html)
        self.assertIn("Really delete",html)
        self.assertIn("delete-prepared",html)
        self.assertIn('"X-Ausmalwiese-CSRF"',html)
        self.assertIn('"If-Match":catalogEtag',html)
        self.assertIn("catalogEtag=catalogValidator(d.catalog_sha256)",html)
        self.assertIn("if(changed){clearErr();clearEditPreviews()}",html)
        self.assertNotIn('catalogEtag=r.headers.get("ETag")',html)
        self.assertIn('Delete removes a page and its files permanently',html)
        self.assertIn("state/admin-publish/logs",installer)
        contract=json.loads((ROOT/"ops/contracts/coloring-pages-admin-publish-v1.json").read_text())
        self.assertEqual(contract["listener"],{"host":"127.0.0.1","port":8765})
        self.assertEqual(contract["publication"]["category_selection"],"explicit-owner-ui-selection")
        self.assertFalse(contract["publication"]["automatic_retry"])
        self.assertEqual(contract["publication"]["shared_lock"],"/srv/coloring-pages-content/state/drive-ingest/.lock")
        self.assertEqual(contract["upload"]["archive_role"],"draft-png-handoff-only")
        self.assertEqual(contract["upload"]["allowed_members"],"top-level-png-only-no-manifest-or-metadata-files")
        gate=contract["publication"]["print_quality_gate"]
        self.assertEqual(gate["execution_order"],["prepare-all","validate-all","allocate-ids","import"])
        self.assertTrue(gate["fail_before_id_allocation_on_any_prepare_or_validate_failure"])
        master=gate["prepared_master"]
        self.assertEqual(master["portrait_px"],[2480,3508])
        self.assertEqual(master["landscape_px"],[3508,2480])
        self.assertEqual(master["mode"],"RGB-no-alpha")
        self.assertEqual(master["dpi"],"approximately-300x300")
        self.assertEqual(master["outer_border"],"#FFFFFF")
        self.assertEqual(master["safe_margin_mm"],15)
        self.assertEqual(master["safe_margin_px_at_300_dpi"],177)
        self.assertEqual(master["safe_margin_color"],"#FFFFFF")
        self.assertEqual(master["fit"],"aspect-ratio-preserving-centered")
        self.assertEqual(contract["publication"]["zip_member_semantics"],"each-png-is-one-independent-single-page-activity")
        self.assertEqual(contract["runtime"]["source_sha"],"0930f938f957e29c8d6597acbf2b49e0dba37eda")
        self.assertEqual(contract["runtime"]["image_ref"],"ghcr.io/rozkalnsandris/coloring-pages@sha256:d5546fac6922c3b01645f59d8c7d0658cbbcbe1a4eac3ccdd629621da863777c")
        self.assertEqual(admin.IMAGE,contract["runtime"]["image_ref"])
        self.assertEqual(contract["publication"]["multi_topic"]["issue"],1287)
        self.assertEqual(contract["publication"]["multi_topic"]["max_topics"],21)
        self.assertNotIn("sha256:c6a51aa4ffcf3911e8d4118fbbedfd153e155fe4fcf5a8485ea539d238b9a049",MODULE.read_text())
        self.assertTrue(contract["publication"]["multi_category"]["image_pin_changed"])
        self.assertEqual(contract["publication"]["multi_category"]["pinned_source_sha"],"5d67bd1957ec95fb3aaa185cc930d6ea116f67b2")
        self.assertEqual(contract["publication"]["multi_category"]["status"],"source-pinned-awaiting-owner-authorized-live-install")
        manager=contract["catalog_management"]
        self.assertEqual(manager["issue"],1172)
        self.assertEqual(manager["validator"],"strong-sha256-etag")
        self.assertEqual(manager["write_precondition"],"If-Match-required")
        self.assertEqual(manager["editable_fields"],["title","category","categories","topics","age","difficulty"])
        self.assertTrue(manager["physical_delete"])
        self.assertEqual(manager["lifecycle_issue"],1174)
        self.assertEqual(manager["delete_issue"],1178)
        self.assertEqual(manager["archive"]["endpoint"],"POST /api/catalog/archive")
        self.assertEqual(manager["archive"]["transition"],["prepared","archived","restored","delete-prepared","deleted"])
        self.assertTrue(manager["archive"]["persist_before_catalog_removal"])
        self.assertFalse(manager["archive"]["media_deleted"])
        self.assertFalse(manager["archive"]["originals_deleted"])
        self.assertEqual(manager["restore"]["endpoint"],"POST /api/catalog/restore")
        self.assertTrue(manager["restore"]["requires_live_id_absent"])
        self.assertEqual(manager["restore"]["terminal_archive_state"],"restored")
        deletion=manager["permanent_delete"]
        self.assertEqual(deletion["endpoint"],"POST /api/archive/delete")
        self.assertEqual(deletion["source_state"],"archived-only")
        self.assertEqual(deletion["confirmation"],["exact-id","literal-DELETE"])
        self.assertTrue(deletion["requires_live_id_absent"])
        self.assertTrue(deletion["persist_delete_prepared_before_file_mutation"])
        self.assertEqual(deletion["max_files"],128)
        self.assertEqual(deletion["max_total_bytes"],1073741824)
        self.assertFalse(deletion["catalog_deleted"])
        self.assertFalse(deletion["archive_tombstone_deleted"])
        self.assertFalse(deletion["drive_deleted"])
        self.assertFalse(deletion["automatic_retry"])
        self.assertFalse(deletion["automatic_rollback"])
        self.assertFalse(deletion["automatic_cleanup"])
        direct=manager["direct_delete"]
        self.assertEqual(direct["endpoint"],"POST /api/catalog/delete")
        self.assertEqual(direct["source_state"],"live-catalog")
        self.assertEqual(direct["confirmation"],["exact-id","literal-DELETE"])
        self.assertTrue(direct["persist_delete_prepared_before_file_mutation"])
        self.assertEqual(direct["transition"],["delete-prepared","deleted"])
        self.assertIn("/srv/coloring-pages-content/inbox/<id>-<index>.png-if-exact-regular-file-exists",direct["exact_targets"])
        reservation=manager["id_reservation"]
        self.assertTrue(reservation["deleted_tombstones"])
        self.assertFalse(reservation["reuse_deleted_id"])
        csrf=contract["trust"]["csrf"]
        self.assertEqual(csrf["header"],"X-Ausmalwiese-CSRF")
        self.assertEqual(csrf["fetch_metadata"],"reject-cross-site")
        maintenance=contract["maintenance"]
        self.assertIn("GET /api/jobs/active",maintenance["full_install_guard"])
        self.assertEqual(maintenance["active_or_unknown"],"fail-closed-no-install-no-restart")
        self.assertIn("no daemon-reload or service restart",maintenance["ui_only_mode"])
        readiness=maintenance["post_restart_readiness"]
        self.assertEqual(readiness["endpoint"],"http://127.0.0.1:8765/")
        self.assertEqual(readiness["attempts"],10)
        self.assertEqual(readiness["per_attempt_timeout_seconds"],0.25)
        self.assertEqual(readiness["interval_seconds"],0.25)
        self.assertLessEqual(readiness["max_window_seconds"],5)
        self.assertEqual(readiness["failure"],"terminal-no-second-restart-or-installer-retry")
        self.assertFalse(maintenance["automatic_retry"])
        self.assertFalse(maintenance["automatic_rollback"])
        self.assertFalse(maintenance["automatic_cleanup"])
        recovery=contract["recovery"]
        self.assertEqual(recovery["reload"],"restore-existing-job-and-resume-polling")
        self.assertEqual(recovery["transient_polling"],"bounded-exponential-backoff-max-10s-no-permanent-stop")
        self.assertEqual(recovery["post_restart"],"queued-or-running-persisted-jobs-become-failed-interrupted")
        self.assertTrue(recovery["preserve_partial_results"])
        self.assertFalse(recovery["automatic_retry"])
        self.assertFalse(recovery["automatic_requeue"])
        diagnostics=contract["diagnostics"]
        self.assertEqual(diagnostics["log_path"],"/srv/coloring-pages-content/state/admin-publish/logs/admin-publish.log")
        self.assertEqual(diagnostics["directory_mode"],"0700")
        self.assertEqual(diagnostics["file_mode"],"0600")
        self.assertEqual(diagnostics["rotation"]["handler"],"logging.handlers.TimedRotatingFileHandler")
        self.assertEqual(diagnostics["rotation"]["when"],"midnight")
        self.assertEqual(diagnostics["rotation"]["explicit_age_prune_days"],7)
        self.assertFalse(diagnostics["global_journald_retention_change"])
        activity=diagnostics["activity_api"]
        self.assertEqual(activity["endpoint"],"GET /api/activity")
        self.assertEqual(activity["max_events"],200)
        self.assertEqual(activity["max_single_log_bytes"],2097152)
        self.assertEqual(activity["max_total_log_bytes"],4194304)
        self.assertFalse(activity["raw_log_lines"])
        self.assertFalse(activity["log_mutation"])
        forbidden=" ".join(diagnostics["forbidden"]).lower()
        for word in ("headers","cookies","tokens","credentials","environment","stdout","stderr","traceback"):
            self.assertIn(word,forbidden)

    def test_taxonomy_is_dynamic_and_rejects_invalid_registry(self):
        data={
          "categories":{"schema":"rozkalns.coloring-pages.categories.v1","categories":[{"id":"jahreszeiten","label":"Jahreszeiten & Feste"}]},
          "topics":{"schema":"rozkalns.coloring-pages.topics.v1","topics":[{"id":"weihnachten","label":"Weihnachten","kind":"seasonal"}]},
        }
        class Reply:
            status=200
            def __init__(self,url,payload):self.url,self.payload=url,payload
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def geturl(self):return self.url
            def read(self,limit):return self.payload[:limit]
        class Opener:
            def open(self,req,timeout):
                headers=dict(req.header_items())
                assert headers["Accept"]=="application/json"
                assert headers["Cache-control"]=="no-store"
                assert headers["User-agent"]=="Ausmalwiese-Admin/1.0"
                key="categories" if req.full_url.endswith("/categories.json") else "topics"
                return Reply(req.full_url,json.dumps(data[key]).encode())
        with patch.object(admin,"build_opener",return_value=Opener()):
            first=admin.load_taxonomy()
            self.assertIn("weihnachten",first["topics"])
            data["topics"]["topics"].append({"id":"laterne","label":"Laterne","kind":"seasonal"})
            second=admin.load_taxonomy()
            self.assertIn("laterne",second["topics"])
            self.assertNotEqual(first["version"],second["version"])
            for bad in [
                {"schema":"wrong","topics":[]},
                {"schema":data["topics"]["schema"],"topics":[data["topics"]["topics"][0]]*2},
                {"schema":data["topics"]["schema"],"topics":[{"id":"oops","label":"Test","kind":"unknown"}]},
            ]:
                with self.subTest(bad=bad):
                    data["topics"]=bad
                    with self.assertRaises(admin.Stop):admin.load_taxonomy()
    def test_multi_category_validation_and_legacy_compatibility(self):
        registry={
            "categories":{"tiere":{}, "jahreszeiten":{}, "lernen":{}},
            "topics":{"weihnachten":{"kind":"seasonal"}, "obst":{"kind":"evergreen"}},
        }
        self.assertEqual(admin.validated_categories("tiere",None,registry),["tiere"])
        chosen=admin.validated_categories("tiere",["tiere","jahreszeiten"],registry)
        self.assertEqual(chosen,["tiere","jahreszeiten"])
        self.assertEqual(admin.validated_topic("weihnachten",chosen,registry),"weihnachten")
        self.assertEqual(admin.validated_topic("obst",chosen,registry),"obst")
        for selected in ([],["jahreszeiten","tiere"],["tiere","tiere"],["tiere","unknown"],"tiere",["tiere",12]):
            with self.subTest(selected=selected),self.assertRaises(admin.Stop):
                admin.validated_categories("tiere",selected,registry)
        with self.assertRaises(admin.Stop):
            admin.validated_topic("weihnachten",["tiere"],registry)
        with self.assertRaises(admin.Stop):
            admin.validated_topic("obst",["jahreszeiten"],registry)
        entry={"id":"1234567","title":"Fuchs","category":"tiere","categories":["tiere","jahreszeiten"],
               "age":"3-6","difficulty":"easy","topics":["weihnachten"]}
        with patch.object(admin,"load_taxonomy",side_effect=AssertionError("archive read must not fetch network")):
            self.assertEqual(admin.validate_catalog_entry(entry,require_current_category=False)["categories"],entry["categories"])
        self.assertEqual(admin.catalog_view_entry(entry)["categories"],entry["categories"])
        legacy=dict(entry);legacy.pop("categories")
        self.assertNotIn("categories",admin.catalog_view_entry(legacy))

    def test_ordered_multi_topic_validation_and_archive_contract(self):
        registry={
            "categories":{"tiere":{}, "jahreszeiten":{}},
            "topics":{"bauernhof":{"kind":"evergreen"},
                      "blumen":{"kind":"evergreen"},
                      "weihnachten":{"kind":"seasonal"}},
        }
        cats=["tiere","jahreszeiten"]
        self.assertEqual(admin.validated_topics("",None,cats,registry),[])
        self.assertEqual(admin.validated_topics("bauernhof",None,cats,registry),["bauernhof"])
        self.assertEqual(admin.validated_topics("bauernhof",["bauernhof","weihnachten","blumen"],cats,registry),
                         ["bauernhof","weihnachten","blumen"])
        self.assertEqual(admin.validated_topics("",[],cats,registry),[])
        for first,chosen,categories in [
            ("bauernhof",["weihnachten","bauernhof"],cats),
            ("bauernhof",["bauernhof","bauernhof"],cats),
            ("bauernhof",["bauernhof","invalid"],cats),
            ("bauernhof",["bauernhof","weihnachten"],["tiere"]),
            ("weihnachten",["weihnachten","bauernhof"],["jahreszeiten"]),
            ("",["bauernhof"],cats),
            ("bauernhof","bauernhof",cats),
            ("bauernhof",[None],cats),
        ]:
            with self.subTest(first=first,chosen=chosen,categories=categories),self.assertRaises(admin.Stop):
                admin.validated_topics(first,chosen,categories,registry)
        entry={"id":"1234567","title":"Farm","category":"tiere","categories":cats,
               "age":"3-6","difficulty":"easy","topics":["bauernhof","weihnachten"]}
        with patch.object(admin,"load_taxonomy",side_effect=AssertionError("archive must not use network")):
            self.assertEqual(admin.validate_catalog_entry(entry,require_current_category=False)["topics"],entry["topics"])
        with patch.object(admin,"load_taxonomy",return_value=registry):
            self.assertEqual(admin.validate_catalog_entry(entry)["topics"],entry["topics"])
            for invalid in (["bauernhof","bauernhof"], ["unknown"], [None]):
                bad=dict(entry,topics=invalid)
                with self.assertRaises(admin.Stop):admin.validate_catalog_entry(bad)

    def test_multi_topic_immutable_capability_gate(self):
        registry={"topics":{"bauernhof":{},"weihnachten":{}}}
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",side_effect=[
            SimpleNamespace(returncode=0,stdout='["bauernhof","weihnachten"]'),
            SimpleNamespace(returncode=0,stdout="--topic --additional-topic"),
        ]):
            admin.require_multi_topic_capability(1,1,["bauernhof","weihnachten"],registry)
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",side_effect=[
            SimpleNamespace(returncode=0,stdout='["bauernhof","weihnachten"]'),
            SimpleNamespace(returncode=0,stdout="--topic"),
        ]):
            with self.assertRaises(admin.Stop):
                admin.require_multi_topic_capability(1,1,["bauernhof","weihnachten"],registry)
        source=MODULE.read_text()
        self.assertLess(source.index("require_multi_topic_capability(uid, gid, topics, registry)"),
                        source.index("job_dir = JOBS / job_id"))
        self.assertLess(source.index("require_multi_topic_capability(uid, gid, job_topics, registry)"),
                        source.index("ids = allocate_ids"))

    def test_pinned_importer_multi_category_gate_and_source_order(self):
        registry={"categories":{"tiere":{}, "jahreszeiten":{}}}
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",side_effect=[
            SimpleNamespace(returncode=0,stdout='["tiere", "jahreszeiten"]'),
            SimpleNamespace(returncode=0,stdout="--additional-category"),
        ]):
            admin.require_multi_category_capability(1,1,["tiere","jahreszeiten"],registry)
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",side_effect=[
            SimpleNamespace(returncode=0,stdout='["tiere", "jahreszeiten"]'),
            SimpleNamespace(returncode=0,stdout="--category"),
        ]):
            with self.assertRaises(admin.Stop):
                admin.require_multi_category_capability(1,1,["tiere","jahreszeiten"],registry)
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",side_effect=[
            SimpleNamespace(returncode=0,stdout='["jahreszeiten", "tiere"]'),
            SimpleNamespace(returncode=0,stdout="--additional-category"),
        ]):
            with self.assertRaises(admin.Stop):
                admin.require_multi_category_capability(1,1,["tiere","jahreszeiten"],registry)
        src=MODULE.read_text()
        self.assertNotIn("docker pull",src)
        self.assertLess(src.index("require_multi_category_capability(uid, gid, selected, registry)"),src.index("job_dir = JOBS / job_id"))
        self.assertLess(src.index("require_multi_category_capability(uid, gid, job_categories, registry)"),src.index("ids = allocate_ids"))
        self.assertIn('"--additional-category", cat',src)
        self.assertIn('("categories" in raw and raw["categories"] is None)',src)
        self.assertIn('matches[0].get("categories") != page_categories',src)

    def test_topic_and_category_gates_before_publication(self):
        src=MODULE.read_text()
        self.assertLess(src.index('require_category_capability(uid, gid, job["category"])'),src.index('ids = allocate_ids'))
        self.assertLess(src.index('require_topic_capability(uid, gid)'),src.index('ids = allocate_ids'))
        self.assertIn('("--topic" if i == 0 else "--additional-topic"), t',src)
        self.assertIn('matches[0].get("topics") != page_topics',src)
        self.assertIn('"topics", "age"',src)
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout='["jahreszeiten"]')):
            admin.require_category_capability(1,1,"jahreszeiten")
            with self.assertRaises(admin.Stop):admin.require_category_capability(1,1,"neue-kategorie")
        with patch.object(admin,"docker_prefix",return_value=["docker","run"]),patch.object(admin.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout="--category")):
            with self.assertRaises(admin.Stop):admin.require_topic_capability(1,1)


class CategoryTopicBindingTests(unittest.TestCase):
    """Private canonical links are not inferred, seeded, or migrated implicitly."""

    def registry(self):
        return {"categories":{"tiere":{"id":"tiere"},"lernen":{"id":"lernen"},
                              "jahreszeiten":{"id":"jahreszeiten"}},
                "topics":{"bauernhof":{"id":"bauernhof","kind":"evergreen"},
                          "weihnachten":{"id":"weihnachten","kind":"seasonal"}},
                "category_schema":admin.MANAGED_SCHEMA,"topic_schema":admin.TOPICS_SCHEMA,
                "category_sha256":"a"*64,"topic_sha256":"b"*64}

    def seed(self):
        return {"schema":admin.LINKS_SCHEMA,"revision":1,
                "links":[{"category":"tiere","topic":"bauernhof"}]}

    def test_canonical_links_and_no_auto_seed(self):
        registry=self.registry()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"category-topic-links.json"
            with patch.object(admin,"LINKS_PATH",path),patch.object(
                    admin,"owner_ids",return_value=(os.geteuid(),os.getegid())),patch.object(
                    admin,"load_taxonomy",return_value=registry):
                self.assertFalse(admin.links_snapshot()["enabled"])
                self.assertFalse(path.exists(),"GET must not create a seed")
                data=admin.links_bytes(self.seed(),registry)
                path.write_bytes(data)
                path.chmod(0o600)
                self.assertEqual(admin.read_links(registry)[0],self.seed())
                self.assertEqual(admin.read_links(registry)[1],
                                 __import__("hashlib").sha256(data).hexdigest())
                self.assertTrue(admin.links_snapshot()["enabled"])
                path.chmod(0o644)
                with self.assertRaises(admin.Stop):admin.read_links(registry)
                path.chmod(0o600)
                path.unlink()
                path.symlink_to(Path(temp)/"missing")
                with self.assertRaises(admin.Stop):admin.read_links(registry)

    def test_strict_ids_kinds_uniqueness_and_references(self):
        registry=self.registry()
        valid=self.seed()
        admin.links_bytes(valid,registry)
        bad=[
            dict(valid,revision=True),
            dict(valid,links=[{"category":"tiere","topic":"weihnachten"}]),
            dict(valid,links=[{"category":"jahreszeiten","topic":"bauernhof"}]),
            dict(valid,links=[{"category":"unknown","topic":"bauernhof"}]),
            dict(valid,links=valid["links"]*2),
            dict(valid,links=[{"category":"tiere","topic":"bauernhof","unknown":1}]),
        ]
        for entry in bad:
            with self.subTest(entry=entry),self.assertRaises(admin.Stop):
                admin.links_bytes(entry,registry)

    def test_manual_link_unlink_and_stale_gate(self):
        categories={"schema":admin.MANAGED_SCHEMA,"revision":1,"categories":[
            {"id":"tiere","label":"Tiere"},{"id":"fahrzeuge","label":"Fahrzeuge"},
            {"id":"alphabet","label":"Alphabet"},{"id":"lernen","label":"Lernen"},
            {"id":"figuren","label":"Figuren"},{"id":"jahreszeiten","label":"Jahreszeiten & Feste"}]}
        topics={"schema":admin.TOPICS_SCHEMA,"revision":1,"topics":[
            {"id":"bauernhof","label":"Bauernhof","icon":"B","kind":"evergreen","legacy_terms":[]},
            {"id":"weihnachten","label":"Weihnachten","icon":"W","kind":"seasonal","legacy_terms":[],
             "active_from":"11-01","active_to":"01-10"}]}
        registry=admin.local_taxonomy_registry(categories,topics)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            category_path=root/"categories.json"; topic_path=root/"topics.json"
            path=root/"category-topic-links.json"; projection_path=root/"category-topics.json"
            category_path.write_bytes(admin.managed_bytes(categories));category_path.chmod(0o644)
            topic_path.write_bytes(admin.topics_canonical_bytes(topics));topic_path.chmod(0o644)
            data=admin.links_bytes(self.seed(),registry)
            path.write_bytes(data);path.chmod(0o600)
            _,projection_data=admin.public_links_projection_bytes(categories,topics,self.seed())
            projection_path.write_bytes(projection_data);projection_path.chmod(0o644)
            with patch.object(admin,"MANAGED_PATH",category_path),patch.object(
                    admin,"TOPICS_PATH",topic_path),patch.object(admin,"LINKS_PATH",path),patch.object(
                    admin,"PUBLIC_LINKS_PATH",projection_path),patch.object(
                    admin,"owner_ids",return_value=(os.geteuid(),os.getegid())),patch.object(
                    admin,"load_taxonomy",return_value=registry),patch.object(
                    admin,"active_jobs",return_value=[]):
                snap=admin.links_snapshot()
                raw={"action":"link","category":"lernen","topic":"bauernhof",
                     "category_sha256":registry["category_sha256"],
                     "topic_sha256":registry["topic_sha256"]}
                self.assertIsNone(admin.change_links(raw,"0"*64))
                self.assertEqual(path.read_bytes(),data)
                doc,sha=admin.change_links(raw,snap["registry_sha256"])
                self.assertEqual(len(doc["links"]),2)
                self.assertEqual(doc["revision"],2)
                self.assertEqual(admin.read_links(registry)[1],sha)
                with self.assertRaises(admin.Stop):admin.change_links(raw,sha)
                with patch.object(admin,"active_jobs",return_value=[{"status":"queued"}]),self.assertRaises(admin.Stop):
                    admin.change_links(dict(raw,action="unlink"),sha)
                other,sha2=admin.change_links(dict(raw,action="unlink"),sha)
                self.assertEqual(len(other["links"]),1)
                self.assertEqual(other["revision"],3)
                self.assertEqual(admin.read_links(registry)[1],sha2)

    def test_linked_topic_kind_cannot_change_with_zero_page_usage(self):
        # A topic can have zero pages but still be explicitly linked; changing
        # its kind would break the pinned seasonal/evergreen link contract.
        old = {"id": "bauernhof", "label": "Bauernhof", "icon": "B",
               "kind": "evergreen", "legacy_terms": []}
        new = dict(old, kind="seasonal", active_from="12-01", active_to="02-29")
        doc = {"schema": admin.TOPICS_SCHEMA, "revision": 1, "topics": [old]}
        digest = "d" * 64
        snapshot = {"enabled": True, "registry_sha256": digest,
                    "counts": {"bauernhof": {"catalog": 0, "archive": 0}}}
        categories={"schema":admin.MANAGED_SCHEMA,"revision":1,"categories":[
            {"id":"tiere","label":"Tiere"},{"id":"fahrzeuge","label":"Fahrzeuge"},
            {"id":"alphabet","label":"Alphabet"},{"id":"lernen","label":"Lernen"},
            {"id":"figuren","label":"Figuren"},{"id":"jahreszeiten","label":"Jahreszeiten & Feste"}]}
        with patch.object(admin, "topics_snapshot", return_value=snapshot), patch.object(
                admin, "active_jobs", return_value=[]), patch.object(
                admin, "read_topics_registry", return_value=(doc, digest)), patch.object(
                admin, "read_managed", return_value=(categories, "a" * 64)), patch.object(
                admin, "read_links", return_value=(self.seed(), "e" * 64)), patch.object(
                admin, "require_current_public_links_projection", return_value=None):
            with self.assertRaisesRegex(admin.Stop, "linked topic kind cannot change"):
                admin.change_topics({"action": "update", "topic": new}, digest)

    def test_linked_topic_validation_preserves_unchanged_legacy(self):
        registry=self.registry()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"links.json"
            path.write_bytes(admin.links_bytes(self.seed(),registry))
            path.chmod(0o600)
            with patch.object(admin,"LINKS_PATH",path),patch.object(
                    admin,"owner_ids",return_value=(os.geteuid(),os.getegid())):
                admin.validate_linked_topics(["bauernhof"],["tiere"],registry)
                with self.assertRaises(admin.Stop):
                    admin.validate_linked_topics(["bauernhof"],["lernen"],registry)
                legacy={"category":"lernen","categories":["lernen"],"topics":["bauernhof"]}
                admin.validate_linked_topics(["bauernhof"],["lernen"],registry,previous=legacy)
                with self.assertRaises(admin.Stop):
                    admin.validate_linked_topics(["bauernhof"],["jahreszeiten"],registry,previous=legacy)


class ManagerProbeLatencyTests(unittest.TestCase):
    """All probes are mocked: no host Docker, runtime registry or data reads."""

    @staticmethod
    def completed_help(stdout=None, code=0):
        return SimpleNamespace(
            returncode=code,
            stdout=stdout if stdout is not None else (
                "--categories-sha256 --additional-category "
                "--topics-sha256 --additional-topic"))

    @staticmethod
    def encoded_response(digest="a" * 64, help_stdout=None, help_code=0,
                         validator_code=0, schema=1):
        return json.dumps({
            "schema": schema, "checks": [
                {"code": help_code, "stdout": (
                    help_stdout if help_stdout is not None else
                    "--categories-sha256 --additional-category --topics-sha256 --additional-topic")},
                {"code": validator_code, "stdout": "sha256=" + digest}
            ]
        }, separators=(",", ":"))

    def test_single_container_executes_both_original_checks_with_hardened_flags(self):
        import contextlib
        import io
        import sys

        docker_calls, inner_calls = [], []
        category_digest, topic_digest = "a" * 64, "b" * 64
        first_image = admin.IMAGE
        second_image = "ghcr.io/rozkalnsandris/coloring-pages@sha256:" + "f" * 64

        def fake_run(cmd, **kwargs):
            if cmd[0] != admin.DOCKER:
                inner_calls.append(list(cmd))
                self.assertEqual(kwargs["timeout"], 30)
                self.assertFalse(kwargs["check"])
                self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
                if list(cmd) == [admin.IMPORTER, "--help"]:
                    return self.completed_help()
                digest = (category_digest if "coloring_pages_categories.py" in cmd[1]
                          else topic_digest)
                self.assertEqual(cmd[0], "/usr/bin/python3")
                self.assertEqual(list(cmd[2:4]), ["validate", "--registry"])
                return SimpleNamespace(returncode=0, stdout="sha256=" + digest)

            docker_calls.append(list(cmd))
            self.assertEqual(kwargs["timeout"], 65)
            self.assertFalse(kwargs["check"])
            self.assertEqual(cmd.count("--entrypoint"), 1)
            self.assertEqual(cmd[cmd.index("--entrypoint") + 1], "/usr/bin/python3")
            self.assertIn("--pull=never", cmd)
            self.assertIn("--read-only", cmd)
            self.assertIn("--cap-drop", cmd)
            self.assertIn("ALL", cmd)
            self.assertIn("--network", cmd)
            self.assertIn("none", cmd)
            self.assertIn("--security-opt", cmd)
            self.assertIn("no-new-privileges:true", cmd)
            self.assertIn("--user", cmd)
            self.assertIn("--mount", cmd)
            self.assertIn(admin.IMAGE, cmd)

            idx = cmd.index("-c")
            self.assertIn("CAPABILITY_PROBE_SCRIPT", admin.__dict__)
            stdout = io.StringIO()
            with patch.object(sys, "argv", ["-c", *cmd[idx + 2:]]), contextlib.redirect_stdout(stdout):
                exec(cmd[idx + 1], {"__name__": "__main__"})
            return SimpleNamespace(returncode=0, stdout=stdout.getvalue())

        with patch.object(admin, "owner_ids", return_value=(1, 1)), patch.object(
                admin.subprocess, "run", side_effect=fake_run):
            self.assertTrue(admin.importer_v2_capability(category_digest))
            self.assertTrue(admin.immutable_topics_capability(topic_digest))
            # Warm reads never reuse a previous yes/no result.
            self.assertTrue(admin.importer_v2_capability(category_digest))
            with patch.object(admin, "IMAGE", second_image):
                self.assertTrue(admin.immutable_topics_capability(topic_digest))

        self.assertEqual(len(docker_calls), 4, "one Docker start per manager read")
        self.assertEqual(len(inner_calls), 8, "BOTH original checks per read")
        self.assertTrue(all(first_image in cmd for cmd in docker_calls[:3]))
        self.assertIn(second_image, docker_calls[3])
        self.assertEqual(inner_calls.count([admin.IMPORTER, "--help"]), 4)

    def test_digest_registry_change_and_failure_modes_fail_closed(self):
        digest = "a" * 64
        good = self.encoded_response(digest)
        with patch.object(admin, "owner_ids", return_value=(1, 1)):
            with patch.object(admin.subprocess, "run", return_value=SimpleNamespace(
                    returncode=0, stdout=good)) as runner:
                self.assertTrue(admin.importer_v2_capability(digest))
                self.assertFalse(admin.importer_v2_capability("b" * 64))
                self.assertFalse(admin.immutable_topics_capability("b" * 64))
                self.assertEqual(runner.call_count, 3, "registry revision forces new probe")

            malformed = [
                "{not json", "", "[]" * 2, good + "{}",
                json.dumps({"schema": 2, "checks": json.loads(good)["checks"]}),
                json.dumps({"schema": 1, "checks": json.loads(good)["checks"][:1]}),
                json.dumps({"schema": 1, "checks": [{"code": 0, "stdout": "sha256=" + digest}, {}]}),
                self.encoded_response(digest, help_stdout="--categories-sha256"),
                self.encoded_response(digest, help_code=1),
                self.encoded_response(digest, validator_code=1),
                self.encoded_response("f" * 64),
            ]
            for body in malformed:
                with self.subTest(body=body[:45]), patch.object(
                        admin.subprocess, "run", return_value=SimpleNamespace(
                            returncode=0, stdout=body)):
                    self.assertFalse(admin.importer_v2_capability(digest))
            for code in (1, 2):
                with patch.object(admin.subprocess, "run", return_value=SimpleNamespace(
                        returncode=code, stdout=good)):
                    self.assertFalse(admin.importer_v2_capability(digest))
            with patch.object(admin.subprocess, "run", return_value=SimpleNamespace(
                    returncode=0, stdout="x" * 65537)):
                self.assertFalse(admin.importer_v2_capability(digest))
            with patch.object(admin.subprocess, "run", side_effect=OSError("docker unavailable")):
                self.assertFalse(admin.importer_v2_capability(digest))
            with patch.object(admin.subprocess, "run", side_effect=subprocess.TimeoutExpired("docker", 65)):
                self.assertFalse(admin.immutable_topics_capability(digest))
            # A stale failure cannot be returned as a success on the next GET.
            with patch.object(admin.subprocess, "run", return_value=SimpleNamespace(
                    returncode=0, stdout=good)):
                self.assertTrue(admin.importer_v2_capability(digest))

    def test_embedded_inner_probe_failure_never_approves_manager(self):
        import contextlib
        import io
        import sys

        calls = []
        def fake_run(cmd, **kwargs):
            if cmd[0] == admin.DOCKER:
                idx = cmd.index("-c")
                capture = io.StringIO()
                with patch.object(sys, "argv", ["-c", *cmd[idx + 2:]]), contextlib.redirect_stdout(capture):
                    try:
                        exec(cmd[idx + 1], {"__name__": "__main__"})
                    except SystemExit as exc:
                        return SimpleNamespace(returncode=int(exc.code), stdout=capture.getvalue())
                return SimpleNamespace(returncode=0, stdout=capture.getvalue())
            calls.append(cmd)
            if cmd[-1] == "--help":
                return self.completed_help()
            raise subprocess.TimeoutExpired("validator", 30)

        with patch.object(admin, "owner_ids", return_value=(1, 1)), patch.object(
                admin.subprocess, "run", side_effect=fake_run):
            self.assertFalse(admin.importer_v2_capability("a" * 64))
        self.assertEqual(len(calls), 2, "second check timeout fails closed")

    def test_process_wide_two_container_limit_and_no_cache(self):
        import threading
        import time
        from concurrent.futures import ThreadPoolExecutor

        self.assertEqual(admin.CAPABILITY_PROBES._max_workers, 2)
        active, peak, starts = 0, 0, 0
        lock = threading.Lock()

        def fake_docker(cmd, **kwargs):
            nonlocal active, peak, starts
            self.assertEqual(cmd[0], admin.DOCKER)
            self.assertEqual(kwargs["timeout"], 65)
            with lock:
                active += 1
                starts += 1
                peak = max(peak, active)
            time.sleep(0.02)
            with lock:
                active -= 1
            return SimpleNamespace(returncode=0, stdout=self.encoded_response())

        with patch.object(admin, "owner_ids", return_value=(1, 1)), patch.object(
                admin.subprocess, "run", side_effect=fake_docker):
            with ThreadPoolExecutor(max_workers=6) as readers:
                results = [readers.submit(
                    admin.importer_v2_capability if i % 2 else admin.immutable_topics_capability,
                    "a" * 64) for i in range(6)]
                self.assertTrue(all(task.result(timeout=6) for task in results))
        self.assertEqual(starts, 6, "one new container per request, no positive cache")
        self.assertLessEqual(peak, 2, "process-wide capped Docker concurrency")
        self.assertEqual(active, 0)

    def test_taxonomy_digest_mismatch_skips_probe_without_approval(self):
        with patch.object(admin, "load_taxonomy", return_value={
                "category_schema": admin.MANAGED_SCHEMA, "category_revision": 1,
                "category_sha256": "a" * 64,
                "topic_schema": admin.TOPICS_SCHEMA, "topic_revision": 1,
                "topic_sha256": "a" * 64}), patch.object(
                admin, "importer_v2_capability", return_value=True) as category_probe, patch.object(
                admin, "immutable_topics_capability", return_value=True) as topic_probe:
            self.assertFalse(admin.managed_verified({"revision": 2}, "a" * 64))
            self.assertFalse(admin.topics_runtime_verified({"revision": 2}, "a" * 64))
            self.assertFalse(admin.managed_verified({"revision": 1}, "b" * 64))
            self.assertFalse(admin.topics_runtime_verified({"revision": 1}, "b" * 64))
            category_probe.assert_not_called()
            topic_probe.assert_not_called()


class SimplificationTests(unittest.TestCase):
    """Publish-path simplification (2027-01-01): EN title at import time,
    verification after the sync trigger with polling, per-page taxonomy
    and job-carried topic creation."""

    def test_steps_sync_before_verify(self):
        self.assertLess(admin.STEPS.index("Cloudflare Pages Sync anstoßen"),
                        admin.STEPS.index("Veröffentlichung prüfen (Web)"))

    def test_verify_polled_retries_until_deploy_visible(self):
        attempts = []
        def flaky(page_id, activity=None):
            attempts.append(page_id)
            if len(attempts) < 3:
                raise admin.Stop("public web verification failed")
            return "https://ausmalwiese.de/detail.html?id=" + page_id
        with patch.object(admin, "verify_public", side_effect=flaky), \
             patch.object(admin.time, "sleep", lambda _s: None):
            self.assertEqual(admin.verify_public_polled("1234567"),
                             "https://ausmalwiese.de/detail.html?id=1234567")
        self.assertEqual(len(attempts), 3)
        with patch.object(admin, "verify_public", side_effect=admin.Stop("nope")), \
             patch.object(admin, "VERIFY_TIMEOUT_SECONDS", 0), \
             patch.object(admin.time, "sleep", lambda _s: None):
            with self.assertRaises(admin.Stop):
                admin.verify_public_polled("1234567")

    def test_english_title_written_into_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp) / "catalog.json"
            entries = [
                {"id": "1234567", "title": "Apfel", "category": "natur",
                 "age": "3-6", "difficulty": "easy"},
                {"id": "7654321", "title": "Birne", "category": "natur",
                 "age": "3-6", "difficulty": "easy",
                 "translations": {"en": {"title": "Pear", "artwork": "own",
                                          "thumb": "/media/7654321/thumb.webp"}}},
            ]
            catalog.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
            with patch.object(admin, "CATALOG", catalog):
                admin.apply_english_title("1234567", "Apple")
                admin.apply_english_title("7654321", "Pear (updated)")
                with self.assertRaises(admin.Stop):
                    admin.apply_english_title("9999999", "Ghost")
            saved = json.loads(catalog.read_text(encoding="utf-8"))
            self.assertEqual(list(saved[0])[-1], "translations")
            self.assertEqual(saved[0]["translations"], {"en": {"title": "Apple"}})
            self.assertEqual(saved[1]["translations"]["en"]["title"], "Pear (updated)")
            self.assertEqual(saved[1]["translations"]["en"]["artwork"], "own")
            self.assertEqual(saved[1]["translations"]["en"]["thumb"],
                             "/media/7654321/thumb.webp")

    def registry(self):
        return {"categories": {"tiere": {"id": "tiere"}, "lernen": {"id": "lernen"},
                               "jahreszeiten": {"id": "jahreszeiten"}},
                "topics": {"bauernhof": {"id": "bauernhof", "kind": "evergreen"}},
                "category_schema": admin.MANAGED_SCHEMA, "topic_schema": admin.TOPICS_SCHEMA,
                "category_sha256": "a" * 64, "topic_sha256": "b" * 64}

    def test_validate_new_topics(self):
        registry = self.registry()
        topic = {"id": "werkstatt", "label": "Werkstatt", "icon": "\U0001F527",
                 "kind": "evergreen", "legacy_terms": ["werkstatt"]}
        specs = admin.validate_new_topics([{"topic": topic, "category": "tiere"}], registry)
        self.assertEqual(specs[0]["topic"]["id"], "werkstatt")
        with self.assertRaises(admin.Stop):  # already exists
            admin.validate_new_topics(
                [{"topic": dict(topic, id="bauernhof"), "category": "tiere"}], registry)
        with self.assertRaises(admin.Stop):  # seasonal topic needs Jahreszeiten
            admin.validate_new_topics(
                [{"topic": dict(topic, id="neu", kind="seasonal",
                                active_from="01-01", active_to="02-01"),
                  "category": "tiere"}], registry)
        with self.assertRaises(admin.Stop):  # evergreen topic cannot link Jahreszeiten
            admin.validate_new_topics([{"topic": topic, "category": "jahreszeiten"}], registry)
        with self.assertRaises(admin.Stop):  # unknown link category
            admin.validate_new_topics([{"topic": topic, "category": "nope"}], registry)

    def test_validate_page_taxonomy(self):
        registry = self.registry()
        upload = {"files": [{"index": 1}, {"index": 2}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "links.json"
            doc = {"schema": admin.LINKS_SCHEMA, "revision": 1,
                   "links": [{"category": "tiere", "topic": "bauernhof"}]}
            path.write_bytes(admin.links_bytes(doc, registry))
            path.chmod(0o600)
            with patch.object(admin, "LINKS_PATH", path), \
                 patch.object(admin, "owner_ids", return_value=(os.geteuid(), os.getegid())):
                normalized = admin.validate_page_taxonomy(
                    [{"topic": "bauernhof"}, {}], upload, "tiere", ["tiere"], "", [],
                    registry, [])
                self.assertEqual(normalized[0]["topics"], ["bauernhof"])
                self.assertEqual(normalized[0]["categories"], ["tiere"])
                self.assertEqual(normalized[1]["topics"], [])
                with self.assertRaises(admin.Stop):  # count mismatch
                    admin.validate_page_taxonomy([{}], upload, "tiere", ["tiere"], "", [],
                                                 registry, [])
                with self.assertRaises(admin.Stop):  # unknown keys
                    admin.validate_page_taxonomy([{"bogus": 1}, {}], upload, "tiere",
                                                 ["tiere"], "", [], registry, [])

    def test_single_page_worker_per_page_taxonomy_and_english_title(self):
        from contextlib import ExitStack
        import hashlib, shutil
        files = [{"index": i, "staged_name": f"page-{i:03d}.png", "source_name": f"blatt-{i}.png",
                  "sha256": hashlib.sha256(str(i).encode()).hexdigest(), "size_bytes": len(str(i))}
                 for i in (1, 2)]
        upload = {"files": files}
        job_id, upload_id = "a" * 32, "b" * 32
        job = {"job_id": job_id, "upload_id": upload_id, "category": "natur", "topic": "",
               "taxonomy_sha256": "version", "category_topic_links_sha256": "linksha",
               "titles": ["Apfel", "Birne"], "titles_en": ["Apple", None],
               "page_taxonomy": [
                   {"category": "natur", "categories": ["natur"], "topic": "obst", "topics": ["obst"]},
                   {"category": "natur", "categories": ["natur"], "topic": "", "topics": []}],
               "status": "queued", "steps": [], "results": []}
        published, calls, en_calls = [], [], []
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            root = Path(tmp)
            jobs, inbox, originals, uploads = [root / x for x in ("jobs", "inbox", "originals", "uploads")]
            for directory in (jobs, inbox, originals, uploads):
                directory.mkdir()
            (jobs / job_id).mkdir()
            upload_dir = uploads / upload_id
            (upload_dir / "pages").mkdir(parents=True)
            for item in files:
                (upload_dir / "pages" / item["staged_name"]).write_bytes(str(item["index"]).encode())
            lock = root / "lock"
            lock.touch(mode=0o600)
            def update(_job_id, mutate):
                mutate(job)
                return job
            def run(tool, args, uid, gid, **kw):
                calls.append((tool, list(args)))
                if tool == admin.PRINT_MASTER:
                    if args[0] == "prepare":
                        shutil.copyfile(args[1], args[2])
                        return ""
                    return "VALIDATE_PRINT=PASS"
                self.assertEqual(tool, admin.IMPORTER)
                pid = args[args.index("--id") + 1]
                topics = [args[i + 1] for i, a in enumerate(args)
                          if a in ("--topic", "--additional-topic")]
                published.append({"id": pid, "title": args[args.index("--title") + 1],
                                  "category": args[args.index("--category") + 1],
                                  "topics": topics})
                return f"IMPORTED={pid} PAGES=1"
            patches = {"JOBS": jobs, "UPLOADS": uploads, "INBOX": inbox,
                       "ORIGINALS": originals, "MEDIA": root / "media", "PUBLISH_LOCK": lock}
            for key, value in patches.items():
                stack.enter_context(patch.object(admin, key, value))
            mocks = {
                "read_json": {"side_effect": lambda p: job if p.name == "job.json" else upload},
                "existing_storage_dir": {"return_value": upload_dir},
                "owner_ids": {"return_value": (os.geteuid(), os.getegid())},
                "load_taxonomy": {"return_value": {"version": "version"}},
                "validated_categories": {"side_effect":
                    lambda primary, selected, registry: list(selected) if selected is not None else [primary]},
                "validated_topics": {"side_effect":
                    lambda primary, selected, cats, registry: list(selected) if selected is not None
                    else ([primary] if primary else [])},
                "validate_linked_topics": {"return_value": "linksha"},
                "require_category_capability": {}, "require_multi_category_capability": {},
                "require_multi_topic_capability": {}, "require_topic_capability": {},
                "audit": {}, "set_step": {},
                "update_job": {"side_effect": update}, "run_tool": {"side_effect": run},
                "allocate_ids": {"return_value": ["1111111", "2222222"]},
                "reserved_ids": {"return_value": set()},
                "load_catalog": {"side_effect": lambda: (list(published), "sha")},
                "apply_english_title": {"side_effect": lambda pid, t: en_calls.append((pid, t))},
                "sitemap_best_effort": {"return_value": ("current", None)},
                "request_pages_sync": {"return_value": "ausgelöst"},
                "verify_public": {"return_value": "https://ausmalwiese.de/detail.html?id=x"},
            }
            active = {name: stack.enter_context(patch.object(admin, name, **options))
                      for name, options in mocks.items()}
            admin.run_job(job_id)
            self.assertEqual(job["status"], "published", job.get("error"))
            importer_args = [args for tool, args in calls if tool == admin.IMPORTER]
            self.assertEqual(len(importer_args), 2)
            self.assertIn("--topic", importer_args[0])
            self.assertEqual(importer_args[0][importer_args[0].index("--topic") + 1], "obst")
            self.assertNotIn("--topic", importer_args[1])
            self.assertEqual(en_calls, [("1111111", "Apple")])
            self.assertEqual(job["results"][0]["title_en"], "Apple")
            self.assertNotIn("title_en", job["results"][1])
            self.assertEqual(active["verify_public"].call_count, 2)


if __name__=="__main__":unittest.main()
