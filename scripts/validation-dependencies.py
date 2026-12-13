#!/usr/bin/env python3
"""Prepare/check the isolated, test-only balcony validation environment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "ops/requirements"
ARM = REQUIREMENTS / "validation-balcony-cp311-aarch64.txt"
X86 = REQUIREMENTS / "validation-balcony-cp312-x86_64.txt"
FIXTURES = REQUIREMENTS / "ha-admin-wheels.txt"
ENV_NAME = "RPI5_VALIDATION_ENV"
VERSIONS = {"Jinja2": "3.1.6", "MarkupSafe": "3.0.3", "PyYAML": "6.0.3", "websockets": "16.0"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def environment_path() -> Path:
    return Path(os.environ.get(ENV_NAME, str(Path.home() / ".rpi5-validation-v1")))


def directory(path: Path, *, private: bool = False) -> None:
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & (0o077 if private else 0o022),
            "unsafe validation directory metadata")


def regular(path: Path) -> None:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and info.st_nlink == 1 and not info.st_mode & 0o022,
            "unsafe validation file metadata")


def check_location(path: Path) -> None:
    require(os.geteuid() != 0, "validation environment must run as a normal user")
    require(path.is_absolute() and path.parent.resolve(strict=True) == path.parent
            and ".." not in path.parts and not path.is_relative_to(ROOT)
            and not ROOT.is_relative_to(path), "validation environment must be outside the checkout")
    directory(path.parent)


def native_lock() -> Path:
    target = (sys.version_info[:2], platform.machine())
    locks = {((3, 11), "aarch64"): ARM, ((3, 12), "x86_64"): X86}
    require(target in locks and sys.platform == "linux" and platform.python_implementation() == "CPython",
            "unsupported validation Python/architecture (expected Linux CPython 3.11 ARM64 or 3.12 x86-64)")
    return locks[target]


def lock_digest() -> str:
    digest = hashlib.sha256()
    for path in (ARM, X86, FIXTURES):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def wheel_hashes() -> dict[str, str]:
    result = {}
    for lock in (FIXTURES, ARM):
        for line in lock.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#") or (lock == ARM and line == "-r ha-admin-wheels.txt"):
                continue
            match = re.fullmatch(r"https://files\.pythonhosted\.org/packages/\S+/([^/ ]+\.whl) --hash=sha256:([a-f0-9]{64})", line)
            require(match is not None, "invalid pinned ARM64 wheel requirement")
            name, digest = match.groups()
            require(name not in result, "duplicate pinned wheel")
            result[name] = digest
    require(len(result) == len(VERSIONS), "incomplete ARM64 wheel lock")
    return result


def verify_wheels(path: Path) -> None:
    directory(path, private=True)
    expected = wheel_hashes()
    require({item.name for item in path.iterdir()} == set(expected), "validation wheel inventory mismatch")
    for name, digest in expected.items():
        wheel = path / name
        regular(wheel)
        with wheel.open("rb") as handle:
            require(hashlib.file_digest(handle, "sha256").hexdigest() == digest,
                    "validation wheel checksum mismatch")


def verify_environment(path: Path) -> dict[str, str]:
    directory(path, private=True)
    directory(path / "venv")
    python = path / "venv/bin/python3"
    require(python.is_file() and os.access(python, os.X_OK), "validation venv Python missing")
    # Use isolated Python; do not inherit user-site packages or PYTHONPATH.
    code = """
import importlib, importlib.metadata, json, pathlib, sys
prefix = pathlib.Path(sys.argv[1])
if pathlib.Path(sys.prefix) != prefix or sys.prefix == sys.base_prefix:
    raise SystemExit('validation interpreter is not the expected venv')
for distribution, module in [('Jinja2','jinja2'), ('MarkupSafe','markupsafe'), ('PyYAML','yaml'), ('websockets','websockets')]:
    imported = importlib.import_module(module)
    if importlib.metadata.version(distribution) != json.loads(sys.argv[2])[distribution] or not pathlib.Path(imported.__file__).resolve().is_relative_to(prefix):
        raise SystemExit('validation dependency version or origin mismatch: ' + distribution)
from jinja2.nativetypes import NativeEnvironment
from websockets.sync.client import connect
"""
    subprocess.run([str(python), "-IB", "-c", code, str(path / "venv"), json.dumps(VERSIONS)],
                   check=True, stdout=subprocess.DEVNULL)
    verify_wheels(path / "arm64-wheels")
    return {"python": str(python), "wheel_dir": str(path / "arm64-wheels")}


def check(path: Path) -> dict[str, str]:
    check_location(path)
    native_lock()
    directory(path, private=True)
    marker = path / "ready"
    regular(marker)
    require(marker.read_text(encoding="ascii") == lock_digest() + "\n", "validation dependency lock changed")
    return verify_environment(path)


def prepare(path: Path) -> dict[str, str]:
    check_location(path)
    lock = native_lock()
    # Exclusive creation; no implicit repairs, upgrades, retries or deletions.
    path.mkdir(mode=0o700, exist_ok=False)
    directory(path, private=True)
    for name in ("arm64-wheels", "tmp"):
        (path / name).mkdir(mode=0o700)
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull, TMPDIR=str(path / "tmp"))
    subprocess.run([sys.executable, "-IB", "-m", "venv", str(path / "venv")], check=True, env=env, umask=0o077)
    python = path / "venv/bin/python3"
    pip = [str(python), "-IB", "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-input", "--retries", "0", "--timeout", "30"]
    flags = ["--no-index", "--no-cache-dir", "--no-deps", "--only-binary=:all:", "--require-hashes"]
    subprocess.run(pip + ["install", *flags, "-r", str(lock)], check=True, env=env, umask=0o077)
    subprocess.run(pip + ["download", *flags, "--platform", "manylinux2014_aarch64", "--python-version", "3.11",
                   "--implementation", "cp", "--abi", "cp311", "--dest", str(path / "arm64-wheels"), "-r", str(ARM)],
                   check=True, env=env, umask=0o077)
    result = verify_environment(path)
    with (path / "ready").open("x", encoding="ascii") as marker:
        marker.write(lock_digest() + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "check"))
    args = parser.parse_args()
    try:
        result = prepare(environment_path()) if args.operation == "prepare" else check(environment_path())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Validation dependencies STOP: {error}. Prepare the reviewed isolated environment separately as the normal user; no automatic install.", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
