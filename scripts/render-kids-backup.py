#!/usr/bin/env python3
"""Offline V14 materializer; requires private bindings and exact V13 fingerprint."""
import argparse
import hashlib
import re
import runpy
import shlex
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
ANCHOR = 'mkdir -p "$PAYLOAD/backup-metadata"\n'
MEMBER_ANCHOR = "    './etc/rpi-update.conf'; do\n"
MEMBER = "    './backup-metadata/kids-channel-review.sqlite3' \\\n"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("unexpected source anchor")
    return text.replace(old, new, 1)


def render(base, job_template, kids_template, job_db, kids_db, uid, gid, expected_v13):
    previous = runpy.run_path(str(ROOT / "scripts/render-jobscanner-backup.py"))["render"](
        base, job_template, job_db)
    if hashlib.sha256(previous).hexdigest() != expected_v13:
        raise ValueError("unexpected V13 predecessor")
    path = PurePosixPath(kids_db)
    if (not path.is_absolute() or str(path) != kids_db or "//" in kids_db
            or ".." in path.parts or len(path.parts) < 4
            or path.name != "channel-review.sqlite3" or kids_db == job_db
            or not re.fullmatch(r"/[A-Za-z0-9._/-]+", kids_db)):
        raise ValueError("invalid private DB binding")
    if any(type(n) is not int or not 0 < n < 2**31 for n in (uid, gid)):
        raise ValueError("non-root identity required")
    block = replace_once(kids_template, "__PRIVATE_DB_PATH__", shlex.quote(kids_db))
    block = replace_once(block, "__KIDS_UID__", str(uid))
    block = replace_once(block, "__KIDS_GID__", str(gid))
    source = previous.decode("utf-8")
    source = replace_once(source, "V13 (Job Scanner).", "V14 (Job Scanner + Kids).")
    source = replace_once(source, 'echo "backup_version=13"', 'echo "backup_version=14"')
    source = replace_once(source, ANCHOR, block + ANCHOR)
    source = replace_once(source, MEMBER_ANCHOR, MEMBER + MEMBER_ANCHOR)
    return source.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-db", required=True)
    parser.add_argument("--kids-db", required=True)
    parser.add_argument("--kids-uid", type=int, required=True)
    parser.add_argument("--kids-gid", type=int, required=True)
    parser.add_argument("--expected-v13-sha256", required=True)
    args = parser.parse_args()
    try:
        result = render(
            (ROOT / "ops/bin/rpi5-backup").read_bytes(),
            (ROOT / "ops/backup/jobscanner-snapshot.sh.in").read_text(encoding="utf-8"),
            (ROOT / "ops/backup/kids-snapshot.sh.in").read_text(encoding="utf-8"),
            args.job_db, args.kids_db, args.kids_uid, args.kids_gid,
            args.expected_v13_sha256)
    except (ValueError, OSError):
        print("Kids backup materialization rejected", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
