#!/usr/bin/env python3
"""Exercise the V15 embedded snapshot and exact predecessor delta."""
import hashlib
import json
import os
import runpy
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = runpy.run_path(str(ROOT / "tests/test-kids-nightly-backup.py"))
GEN = runpy.run_path(str(ROOT / "scripts/render-kids-backup-v15.py"))
VALIDATION = (ROOT / "ops/backup/kids-v3-validation.py").read_text()
V14 = OLD["SOURCE"]
ARGS = (OLD["BASE"], OLD["JOB"], OLD["KIDS"], VALIDATION, OLD["JPATH"],
        OLD["KPATH"], 1234, 1235, OLD["DIGEST"])
DIGEST = hashlib.sha256(V14.encode()).hexdigest()
SOURCE = GEN["render"](*ARGS, DIGEST).decode()
CODE = SOURCE.split("<<'KIDS_PY' > \"$dst\"\n", 1)[1].split("\nKIDS_PY\n", 1)[0]
NS = {"__name__": "snapshot_v15_test"}
exec(compile(CODE, "embedded_kids_v15", "exec"), NS)


def payload():
    return {"blocked_channels": ["UC"+"A"*22], "allowed_channels": [],
            "blocked_videos": ["fixture0001"], "keywords": ["daba", "piemērs"],
            "allowed_languages": ["lv"], "blocked_categories": ["gaming"],
            "max_seconds": 120}


def encode(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


class V15Tests(unittest.TestCase):
    def test_coloring_pages_successor_preserves_exact_v15(self):
        candidate_gen=runpy.run_path(str(ROOT/'scripts/render-coloring-pages-backup-v15.py'))
        original=SOURCE.encode('utf-8')
        expected=hashlib.sha256(original).hexdigest()
        generated=candidate_gen['render'](original,expected)
        hook,verify=candidate_gen['HOOK'],candidate_gen['VERIFY']
        self.assertEqual(generated.count(hook),1)
        self.assertEqual(generated.count(verify),1)
        self.assertEqual(generated.replace(hook,b'',1).replace(verify,b'',1),original)
        self.assertLess(generated.index(b'\nkids_snapshot\n'),generated.index(hook))
        self.assertLess(generated.index(hook),generated.index(b'tar --numeric-owner'))
        self.assertLess(generated.index(b'age -d -i'),generated.index(verify))
        self.assertLess(generated.index(verify),generated.index(b'rclone copyto'))
        self.assertIn(b'./backup-metadata/coloring-pages-replacement-v2.json',verify)
        subprocess.run(['bash','-n'],input=generated,check=True)
        for invalid,pin in ((original,'0'*64),(generated,hashlib.sha256(generated).hexdigest()),
                            (V14.encode(),DIGEST),(original+b'\n'+candidate_gen['ANCHOR'],
                             hashlib.sha256(original+b'\n'+candidate_gen['ANCHOR']).hexdigest())):
            with self.assertRaises(ValueError):
                candidate_gen['render'](invalid,pin)
        template=(ROOT/'ops/contracts/coloring-pages-replacement-participants-v2.json').read_bytes()
        contract=candidate_gen['materialize_contract'](template,generated)
        parsed=json.loads(contract)
        pins=parsed['participants']['backup-and-restore']['installed']
        self.assertEqual(pins[candidate_gen['CORE']],hashlib.sha256(generated).hexdigest())
        pins[candidate_gen['CORE']]=None
        self.assertEqual(parsed,json.loads(template))
        with self.assertRaises(ValueError):
            candidate_gen['materialize_contract'](contract,generated)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "channel-review.sqlite3"

    def fixture(self, version=3, wal=False):
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        if wal:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        # Historical v1/v2 schema and exact pinned Kids v3 table contract.
        db.executescript(OLD["NS"]["_SCHEMA"] + (OLD["NS"]["_PROFILE_SCHEMA"] if version >= 2 else ""))
        if version == 3:
            db.execute("""CREATE TABLE filter_rules (
    profile TEXT PRIMARY KEY NOT NULL CHECK(profile IN ('profile-1','profile-2')),
    revision INTEGER NOT NULL CHECK(typeof(revision)='integer' AND revision>=0),
    payload TEXT NOT NULL CHECK(length(payload)<=32768)
)""")
            db.executemany("INSERT INTO filter_rules VALUES (?,?,?)",
                [("profile-1", 7, encode(payload())), ("profile-2", 0, encode(
                    {**{k: [] for k in payload() if k != "max_seconds"}, "max_seconds": None}))])
        db.execute("PRAGMA application_id=1263092820")
        db.execute("PRAGMA user_version="+str(version))
        db.execute("INSERT INTO channel_review VALUES('https://www.youtube.com/@fixture','pending')")
        if version >= 2:
            db.execute("INSERT INTO profile_confirmation VALUES('https://www.youtube.com/@fixture',1,123)")
        db.commit()
        for p in self.root.iterdir():
            p.chmod(0o600)
        return db

    def snapshot(self):
        return NS["snapshot"](self.path, os.getuid(), os.getgid())

    def roundtrip(self, version, wal):
        db = self.fixture(version, wal)
        if wal:
            db.execute("UPDATE state SET revision=8")
            if version == 3:
                db.execute("UPDATE filter_rules SET revision=8 WHERE profile='profile-1'")
            db.commit()
        before = self.path.read_bytes()
        expected = list(db.iterdump())
        data = self.snapshot()
        self.assertEqual(data[18:20], b"\x01\x01")
        dest = self.root / "restored.sqlite"
        dest.write_bytes(data)
        with closing(sqlite3.connect(dest.as_uri()+"?mode=ro&immutable=1", uri=True)) as restored:
            NS["validate"](restored)
            self.assertEqual(list(restored.iterdump()), expected)
            self.assertEqual(restored.execute("PRAGMA user_version").fetchone(), (version,))
        self.assertEqual(self.path.read_bytes(), before)

    def test_v1_rollback(self):
        self.roundtrip(1, False)

    def test_v1_wal(self):
        self.roundtrip(1, True)

    def test_v2_rollback(self):
        self.roundtrip(2, False)

    def test_v2_wal(self):
        self.roundtrip(2, True)

    def test_v3_rollback(self):
        self.roundtrip(3, False)

    def test_v3_wal(self):
        self.roundtrip(3, True)

    def test_invalid_payloads(self):
        db = self.fixture()
        for raw in ("{}", "{", json.dumps(payload()), *[encode(payload() | bad) for bad in (
                {"keywords": [" DABA "]}, {"keywords": ["a","a"]},
                {"keywords": ["b","a"]}, {"keywords": ["\x00"]},
                {"blocked_channels": ["synthetic-channel-a"]},
                {"blocked_videos": ["bad"]}, {"allowed_languages": ["LV"]},
                {"blocked_categories": ["Bad"]}, {"max_seconds": True},
                {"max_seconds": 86401}, {"keywords": ["x"*81]})]):
            with self.subTest(raw=raw):
                db.execute("UPDATE filter_rules SET payload=? WHERE profile='profile-1'", (raw,))
                db.commit()
                with self.assertRaises(ValueError):
                    self.snapshot()

    def test_missing_profile_and_revision(self):
        db = self.fixture()
        db.execute("UPDATE filter_rules SET revision=9223372036854775807 WHERE profile='profile-1'")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()
        db.execute("UPDATE filter_rules SET revision=0")
        db.execute("DELETE FROM filter_rules WHERE profile='profile-2'")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_wrong_version_and_schema(self):
        db = self.fixture()
        db.execute("PRAGMA user_version=4")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()
        db.execute("PRAGMA user_version=3")
        db.execute("CREATE TABLE extra(x)")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_exact_delta(self):
        subprocess.run(["bash","-n"], input=SOURCE, text=True, check=True)
        # The predecessor contains both snapshot blocks with duplicate Python anchors.
        job_start = V14.index("# Job Scanner: only the active SQLite DB")
        kids_start = V14.index("# Kids: only the active public-review SQLite DB")
        self.assertIn(V14[job_start:kids_start], SOURCE)
        self.assertEqual(SOURCE.count("def validate_v3("), 1)
        self.assertNotIn("validate_v3", SOURCE.split("JOBSCANNER_PY\n", 1)[0])
        restored = SOURCE.replace("V15 (Job Scanner + Kids v3).", "V14 (Job Scanner + Kids).", 1)
        restored = restored.replace("backup_version=15", "backup_version=14", 1)
        restored = restored.replace("\n\n"+VALIDATION.rstrip()+"\n\n\ndef check_path", "\n\ndef check_path", 1)
        restored = restored.replace("version not in (1, 2, 3)", "version not in (1, 2)", 1)
        restored = restored.replace('reference.executescript(_SCHEMA + (_PROFILE_SCHEMA if version >= 2 else "") + (_FILTER_SCHEMA + ";" if version == 3 else ""))',
            'reference.executescript(_SCHEMA + (_PROFILE_SCHEMA if version == 2 else ""))', 1)
        restored = restored.replace('raise ValueError("integrity failure")\n    if version == 3:\n        validate_v3(db)',
            'raise ValueError("integrity failure")', 1)
        self.assertEqual(restored, V14)
        with self.assertRaises(ValueError):
            GEN["render"](*ARGS, "0"*64)
        with self.assertRaisesRegex(ValueError, "unexpected predecessor"):
            GEN["render"](OLD["CURRENT_BASE"], *ARGS[1:], DIGEST)


if __name__ == "__main__":
    unittest.main()
