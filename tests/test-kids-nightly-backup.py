#!/usr/bin/env python3
"""Exercise the exact embedded Kids snapshot with synthetic SQLite only."""
import hashlib
import os
import runpy
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Reuse the exact historical V12 bytes from the V13 regression, not HEAD.
PREDECESSOR = runpy.run_path(str(ROOT / "tests/test-jobscanner-nightly-backup.py"))
BASE = PREDECESSOR["BASE"]
CURRENT_BASE = PREDECESSOR["CURRENT_BASE"]
JOB = (ROOT / "ops/backup/jobscanner-snapshot.sh.in").read_text()
KIDS = (ROOT / "ops/backup/kids-snapshot.sh.in").read_text()
JPATH = "/srv/fixture/jobscanner/data/jobs.db"
KPATH = "/srv/fixture/kids/channel-review.sqlite3"
GEN = runpy.run_path(str(ROOT / "scripts/render-kids-backup.py"))
V13 = runpy.run_path(str(ROOT / "scripts/render-jobscanner-backup.py"))["render"](BASE, JOB, JPATH)
DIGEST = hashlib.sha256(V13).hexdigest()
SOURCE = GEN["render"](BASE, JOB, KIDS, JPATH, KPATH, 1234, 1235, DIGEST).decode()
CODE = SOURCE.split("<<'KIDS_PY' > \"$dst\"\n", 1)[1].split("\nKIDS_PY\n", 1)[0]
NS = {"__name__": "snapshot_test"}
exec(compile(CODE, "embedded_kids", "exec"), NS)


class KidsBackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "channel-review.sqlite3"
        self.uid, self.gid = os.getuid(), os.getgid()

    def fixture(self, version=2, wal=False):
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        if wal:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        db.executescript(NS["_SCHEMA"] + (NS["_PROFILE_SCHEMA"] if version == 2 else ""))
        db.execute("PRAGMA application_id=1263092820")
        db.execute("PRAGMA user_version=" + str(version))
        db.execute("INSERT INTO channel_review VALUES('https://www.youtube.com/@fixture','pending')")
        if version == 2:
            db.execute("INSERT INTO profile_confirmation VALUES('https://www.youtube.com/@fixture',1,123)")
        db.execute("UPDATE state SET revision=7")
        db.commit()
        for p in self.root.iterdir():
            p.chmod(0o600)
        return db

    def snapshot(self):
        return NS["snapshot"](self.path, self.uid, self.gid)

    def check_roundtrip(self, version, wal):
        db = self.fixture(version, wal)
        if wal:
            db.execute("UPDATE state SET revision=8")
            db.commit()
        before = self.path.read_bytes()
        expected = list(db.iterdump())
        data = self.snapshot()
        self.assertEqual(data[18:20], b"\x01\x01")
        dest = self.root / "restored.sqlite"
        dest.write_bytes(data)
        with closing(sqlite3.connect(dest.as_uri()+"?mode=ro&immutable=1", uri=True)) as copy:
            self.assertEqual(list(copy.iterdump()), expected)
            self.assertEqual(copy.execute("PRAGMA user_version").fetchone(), (version,))
            self.assertEqual(copy.execute("PRAGMA application_id").fetchone(), (1263092820,))
        self.assertEqual(self.path.read_bytes(), before)

    def test_v1_rollback(self):
        self.check_roundtrip(1, False)

    def test_v1_wal(self):
        self.check_roundtrip(1, True)

    def test_v2_rollback(self):
        self.check_roundtrip(2, False)

    def test_v2_wal(self):
        self.check_roundtrip(2, True)

    def test_missing_and_corrupt(self):
        with self.assertRaises((OSError, ValueError)):
            self.snapshot()
        self.path.write_bytes(b"not sqlite")
        self.path.chmod(0o600)
        with self.assertRaises(sqlite3.DatabaseError):
            self.snapshot()

    def test_wrong_version_id_and_schema(self):
        db = self.fixture()
        for sql, restore in (
            ("PRAGMA user_version=9", "PRAGMA user_version=2"),
            ("PRAGMA application_id=1263092819", "PRAGMA application_id=1263092820"),
            ("CREATE TABLE extra(x)", "DROP TABLE extra"),
        ):
            db.execute(sql)
            db.commit()
            with self.assertRaises(ValueError):
                self.snapshot()
            db.execute(restore)
            db.commit()

    def test_foreign_key_and_revision(self):
        db = self.fixture()
        db.execute("INSERT INTO profile_confirmation VALUES('unknown',2,123)")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()
        db.execute("DELETE FROM profile_confirmation WHERE url='unknown'")
        db.execute("DELETE FROM state")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_unsafe_metadata_and_sidecar(self):
        self.fixture()
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.snapshot()
        self.path.chmod(0o600)
        alias = self.root / "alias.sqlite"
        alias.hardlink_to(self.path)
        with self.assertRaises(ValueError):
            self.snapshot()
        alias.unlink()
        (self.root / (self.path.name+"-wal")).symlink_to(self.path)
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_size_bound(self):
        db = self.fixture()
        db.execute("INSERT INTO channel_review VALUES(zeroblob(17000000),'pending')")
        db.commit()
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_renderer(self):
        subprocess.run(["bash", "-n"], input=SOURCE, text=True, check=True)
        start = SOURCE.index("# Kids: only the active public-review SQLite DB")
        end = SOURCE.index(GEN["ANCHOR"], start)
        restored = SOURCE[:start] + SOURCE[end:]
        restored = restored.replace("V14 (Job Scanner + Kids).", "V13 (Job Scanner).", 1)
        restored = restored.replace("backup_version=14", "backup_version=13", 1)
        self.assertEqual(restored.count(GEN["MEMBER"]), 1)
        self.assertEqual(restored.replace(GEN["MEMBER"], "", 1).encode(), V13)
        self.assertLess(SOURCE.index("\nkids_snapshot\n"), SOURCE.index("tar --numeric-owner"))
        self.assertIn("os.setgroups([])", CODE)
        with self.assertRaisesRegex(ValueError, "unexpected predecessor"):
            GEN["render"](CURRENT_BASE, JOB, KIDS, JPATH, KPATH, 1234, 1235, DIGEST)
        for path, uid, gid, digest in (
            (KPATH, 0, 1235, DIGEST), (KPATH, 1234, 0, DIGEST),
            ("/srv/../channel-review.sqlite3", 1234, 1235, DIGEST),
            (KPATH, 1234, 1235, "0"*64),
        ):
            with self.assertRaises(ValueError):
                GEN["render"](BASE, JOB, KIDS, JPATH, path, uid, gid, digest)


if __name__ == "__main__":
    unittest.main()
