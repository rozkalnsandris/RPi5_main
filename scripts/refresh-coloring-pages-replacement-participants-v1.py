#!/usr/bin/env python3
"""Rebind replacement participant pins after an ADMIN deploy.

The admin installer replaces /usr/local/bin/coloring-pages-admin-publish,
which is a pinned participant of the page-replacement runtime.  If the
installed contract (/usr/local/lib/coloring-pages-replacement/
participants-v2.json), the ACTUAL_RPI5 attestation
(/etc/coloring-pages-replacement/participants-v2.json) and the runtime pin
(/etc/coloring-pages-replacement/runtime-v2.json) are not refreshed with it,
verified_inventory() blocks with 'installed participant source drift' and
the ADMIN UI reports "Page replacement is not active yet".

This helper runs as root from the admin installer (full mode) after the new
admin binary is installed.  When replacement was never provisioned (none of
the three pin files exist) it is a no-op.  Otherwise it:

1. verifies the installed admin binary is exactly the repo source being
   deployed, and that every other participant file still matches the
   previously installed contract (drift fails the deploy, never re-pinned
   silently);
2. verifies the installed replacement library is coherent with the
   provisioned runtime pin (counterpart head + writer source constants);
   the library itself is a coordinated runtime component and is NOT
   updated by an ADMIN deploy;
3. rewrites the contract with the new admin pin, regenerates attestation
   source identities while preserving owner-reviewed exclusion/guard
   evidence and private fingerprints, and rebinds the runtime pin's
   participant hashes.  Counterpart, writer, image, browser and Pillow
   pins are left untouched.

--allow-participant-repin is a one-time operator recovery switch (not used
by the installer) for repairing a contract that was already overwritten
with pins for a not-yet-provisioned library.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

CONTRACT_REL = "usr/local/lib/coloring-pages-replacement/participants-v2.json"
ATTESTATION_REL = "etc/coloring-pages-replacement/participants-v2.json"
RUNTIME_REL = "etc/coloring-pages-replacement/runtime-v2.json"
TEMPLATE_REL = "ops/contracts/coloring-pages-replacement-participants-v2.json"
ADMIN_BINARY = "/usr/local/bin/coloring-pages-admin-publish"
ADMIN_SOURCE_REL = "ops/bin/coloring-pages-admin-publish"
# Participant files the ADMIN installer installs from this repo in the
# same deploy.  Their pins may be rebound, but only when the installed
# bytes are exactly the repo source being deployed; every other
# participant drift still fails the deploy.
REPO_INSTALLED = {
    ADMIN_BINARY: ADMIN_SOURCE_REL,
    "/usr/local/lib/coloring-pages-replacement/coloring_pages_replacement_coordinator_v2.py":
        "ops/lib/coloring_pages_replacement_coordinator_v2.py",
    "/usr/local/lib/coloring-pages-replacement/coloring_pages_replacement_retained_v2.py":
        "ops/lib/coloring_pages_replacement_retained_v2.py",
    "/usr/local/lib/coloring-pages-replacement/coloring_pages_replacement_public_probe_v2.py":
        "ops/lib/coloring_pages_replacement_public_probe_v2.py",
}
RUNTIME_LIB_REL = (
    "usr/local/lib/coloring-pages-replacement/"
    "coloring_pages_replacement_runtime_v2.py"
)


class RefreshError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise RefreshError(message)


def canonical(value) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_json(path: Path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError) as exc:
        fail(f"cannot read JSON {path}: {exc}")


def atomic_write(path: Path, raw: bytes, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".refresh-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def installed_path(prefix: Path, absolute: str) -> Path:
    if not absolute.startswith("/usr/local/"):
        fail(f"participant path outside /usr/local: {absolute}")
    return prefix / absolute.lstrip("/")


def refresh(repo: Path, prefix: Path, allow_repin: bool = False) -> str:
    contract_path = prefix / CONTRACT_REL
    attestation_path = prefix / ATTESTATION_REL
    runtime_path = prefix / RUNTIME_REL
    present = [p.exists() for p in (contract_path, attestation_path, runtime_path)]
    if not any(present):
        return "REPLACEMENT_PARTICIPANT_REFRESH=SKIP_NOT_PROVISIONED"
    if not all(present):
        fail("replacement provisioning is partial; refusing to guess")

    template = read_json(repo / TEMPLATE_REL)
    old_contract = read_json(contract_path)
    attestation = read_json(attestation_path)
    runtime = read_json(runtime_path)

    participants = template.get("participants", {})
    if set(old_contract.get("participants", {})) != set(participants):
        fail("installed contract participant coverage drift")
    if set(attestation.get("participants", {})) != set(participants):
        fail("attestation participant coverage drift")
    for name, spec in participants.items():
        if old_contract["participants"][name].get("status") != spec["status"]:
            fail(f"installed contract status drift for {name}")
        if set(old_contract["participants"][name].get("installed", {})) != set(
            spec["installed"]
        ):
            fail(f"installed contract path coverage drift for {name}")

    # Files installed from this repo must be exactly the deployed source.
    for absolute, source_rel in REPO_INSTALLED.items():
        installed = installed_path(prefix, absolute)
        if not installed.is_file() or sha(installed.read_bytes()) != sha(
            (repo / source_rel).read_bytes()
        ):
            fail(f"installed participant does not match deployed repo source: {absolute}")

    # Installed library must be coherent with the provisioned runtime pin.
    lib_text = (prefix / RUNTIME_LIB_REL).read_text(errors="strict")
    counterpart = re.search(r"^COUNTERPART_HEAD = '([0-9a-f]{40})'", lib_text, re.M)
    writer = re.search(r"^WRITER_SOURCE = '([0-9a-f]{64})'", lib_text, re.M)
    if not counterpart or not writer:
        fail("installed replacement library constants not found")
    if counterpart.group(1) != runtime.get("counterpart_head"):
        fail("installed library counterpart does not match runtime pin")
    if writer.group(1) != runtime.get("writer_sha256"):
        fail("installed library writer does not match runtime pin")

    # Hash every installed participant; only files the installer just
    # installed from this repo may differ from the previous contract.
    contract = {"schema": old_contract["schema"], "participants": {}}
    for name, spec in old_contract["participants"].items():
        installed = {}
        for absolute, old_digest in spec["installed"].items():
            destination = installed_path(prefix, absolute)
            if not destination.is_file():
                fail(f"participant file missing: {absolute}")
            digest = sha(destination.read_bytes())
            private = absolute in (
                attestation["participants"][name].get(
                    "private_file_fingerprints", {}
                )
            )
            if digest != old_digest and (
                absolute not in REPO_INSTALLED and (not allow_repin or private)
            ):
                # Private backup sources are never re-pinned to new bytes.
                fail(f"installed participant source drift: {absolute}")
            installed[absolute] = digest
        contract["participants"][name] = {
            "status": spec["status"],
            "installed": installed,
        }

    contract_raw = canonical(contract)
    atomic_write(contract_path, contract_raw, 0o644)

    new_attestation = dict(attestation)
    new_attestation["contract_sha256"] = sha(contract_raw)
    new_participants = {}
    for name, spec in contract["participants"].items():
        observed = dict(attestation["participants"][name])
        if observed.get("status") != spec["status"]:
            fail(f"attestation status drift for {name}")
        observed["source_identity_sha256"] = sha(canonical(spec["installed"]))
        if "private_file_fingerprints" in observed:
            # Bytes are already verified against the contract pin above;
            # refresh only the metadata fingerprint (inode/times change
            # when a file is reinstalled with identical bytes).
            fingerprints = {}
            for absolute in observed["private_file_fingerprints"]:
                destination = installed_path(prefix, absolute)
                info = destination.lstat()
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != 0o750
                    or (prefix == Path("/") and (info.st_uid, info.st_gid) != (0, 0))
                ):
                    fail(f"unsafe private backup source: {absolute}")
                fingerprints[absolute] = [
                    info.st_dev, info.st_ino, info.st_mode, info.st_uid,
                    info.st_gid, info.st_nlink, info.st_size,
                    info.st_mtime_ns, info.st_ctime_ns,
                ]
            observed["private_file_fingerprints"] = fingerprints
        new_participants[name] = observed
    new_attestation["participants"] = new_participants
    attestation_raw = canonical(new_attestation)
    atomic_write(attestation_path, attestation_raw, 0o644)

    runtime["participant_contract_sha256"] = sha(contract_raw)
    runtime["participant_evidence_sha256"] = sha(attestation_raw)
    atomic_write(runtime_path, canonical(runtime), 0o644)

    return (
        "REPLACEMENT_PARTICIPANT_REFRESH=PASS "
        f"contract_sha256={sha(contract_raw)} "
        f"evidence_sha256={sha(attestation_raw)}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--prefix", default="/")
    parser.add_argument("--allow-participant-repin", action="store_true")
    args = parser.parse_args()
    try:
        if os.geteuid() != 0 and args.prefix == "/":
            fail("participant refresh must run as root")
        print(
            refresh(
                Path(args.repo),
                Path(args.prefix),
                allow_repin=args.allow_participant_repin,
            )
        )
    except (RefreshError, OSError) as exc:
        print(f"REPLACEMENT_PARTICIPANT_REFRESH=FAIL error={exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
