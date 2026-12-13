#!/usr/bin/env python3
"""Offline V15 successor; preserve the exact V14 predecessor and extend validation."""
import argparse
import hashlib
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render(base, job_template, kids_template, validation, job_db, kids_db,
           uid, gid, expected_v13, expected_v14):
    gen = runpy.run_path(str(ROOT / "scripts/render-kids-backup.py"))
    previous = gen["render"](base, job_template, kids_template, job_db, kids_db,
                             uid, gid, expected_v13)
    if hashlib.sha256(previous).hexdigest() != expected_v14:
        raise ValueError("unexpected V14 predecessor")
    replace = gen["replace_once"]
    source = previous.decode("utf-8")
    source = replace(source, "V14 (Job Scanner + Kids).", "V15 (Job Scanner + Kids v3).")
    source = replace(source, 'echo "backup_version=14"', 'echo "backup_version=15"')
    begin = "<<'KIDS_PY' > \"$dst\"\n"
    end = "\nKIDS_PY\n"
    if source.count(begin) != 1 or source.count(end) != 1:
        raise ValueError("unexpected Kids block")
    prefix, rest = source.split(begin, 1)
    code, suffix = rest.split(end, 1)
    code = replace(code, "\n\ndef check_path(path, uid, gid):",
                   "\n\n" + validation.rstrip() + "\n\n\ndef check_path(path, uid, gid):")
    code = replace(code, "version not in (1, 2)", "version not in (1, 2, 3)")
    code = replace(code,
        'reference.executescript(_SCHEMA + (_PROFILE_SCHEMA if version == 2 else ""))',
        'reference.executescript(_SCHEMA + (_PROFILE_SCHEMA if version >= 2 else "")'
        ' + (_FILTER_SCHEMA + ";" if version == 3 else ""))')
    code = replace(code, 'raise ValueError("integrity failure")',
                   'raise ValueError("integrity failure")\n    if version == 3:\n        validate_v3(db)')
    return (prefix + begin + code + end + suffix).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-db", required=True)
    parser.add_argument("--kids-db", required=True)
    parser.add_argument("--kids-uid", type=int, required=True)
    parser.add_argument("--kids-gid", type=int, required=True)
    parser.add_argument("--expected-v13-sha256", required=True)
    parser.add_argument("--expected-v14-sha256", required=True)
    args = parser.parse_args()
    try:
        result = render(
            (ROOT / "ops/bin/rpi5-backup").read_bytes(),
            (ROOT / "ops/backup/jobscanner-snapshot.sh.in").read_text(encoding="utf-8"),
            (ROOT / "ops/backup/kids-snapshot.sh.in").read_text(encoding="utf-8"),
            (ROOT / "ops/backup/kids-v3-validation.py").read_text(encoding="utf-8"),
            args.job_db, args.kids_db, args.kids_uid, args.kids_gid,
            args.expected_v13_sha256, args.expected_v14_sha256)
    except (ValueError, OSError):
        print("Kids V15 backup materialization rejected", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
