#!/usr/bin/env python3
"""Refresh installed replacement participant sources and their pins on deploy.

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

1. installs every repo-owned participant source from the reviewed
   source mapping (tests/fixtures/...participant-paths-v2.json) to its
   installed path, root-owned, preserving the existing file mode;
2. materializes the participant contract from the repo template, carrying
   over only the private backup-core pin from the previous contract;
3. verifies every installed participant file hashes to the contract
   (the private core is hashed, never printed);
4. regenerates the attestation source identities while preserving the
   owner-reviewed exclusion/guard evidence and private fingerprints;
5. rebinds the runtime pin to the new contract/attestation hashes.

The drift check itself is not weakened: any mismatch fails the deploy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

CONTRACT_REL = "usr/local/lib/coloring-pages-replacement/participants-v2.json"
ATTESTATION_REL = "etc/coloring-pages-replacement/participants-v2.json"
RUNTIME_REL = "etc/coloring-pages-replacement/runtime-v2.json"
TEMPLATE_REL = "ops/contracts/coloring-pages-replacement-participants-v2.json"
MAPPING_REL = "tests/fixtures/coloring-pages-replacement-participant-paths-v2.json"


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


def refresh(repo: Path, prefix: Path) -> str:
    contract_path = prefix / CONTRACT_REL
    attestation_path = prefix / ATTESTATION_REL
    runtime_path = prefix / RUNTIME_REL
    present = [p.exists() for p in (contract_path, attestation_path, runtime_path)]
    if not any(present):
        return "REPLACEMENT_PARTICIPANT_REFRESH=SKIP_NOT_PROVISIONED"
    if not all(present):
        fail("replacement provisioning is partial; refusing to guess")

    template = read_json(repo / TEMPLATE_REL)
    mapping = read_json(repo / MAPPING_REL)
    old_contract = read_json(contract_path)
    attestation = read_json(attestation_path)
    runtime = read_json(runtime_path)

    if set(template) != {"schema", "participants"}:
        fail("participant contract template shape drift")
    participants = template["participants"]
    if set(mapping) != set(participants):
        fail("participant source mapping coverage drift")
    if set(attestation.get("participants", {})) != set(participants):
        fail("attestation participant coverage drift")

    # Materialize the contract: fill null pins (private backup core) from
    # the previously installed contract, never from the repo template.
    contract = {"schema": template["schema"], "participants": {}}
    for name, spec in participants.items():
        installed = {}
        for absolute, digest in spec["installed"].items():
            if digest is None:
                digest = (
                    old_contract.get("participants", {})
                    .get(name, {})
                    .get("installed", {})
                    .get(absolute)
                )
                if not digest:
                    fail(f"no previous pin to carry over for {absolute}")
            installed[absolute] = digest
        contract["participants"][name] = {
            "status": spec["status"],
            "installed": installed,
        }

    # Install repo-owned participant sources, preserving existing modes.
    for name, spec in contract["participants"].items():
        for absolute, digest in spec["installed"].items():
            source_rel = mapping[name].get(absolute)
            destination = installed_path(prefix, absolute)
            if source_rel is None:
                # Private backup core: verify identity by hash only.
                if not destination.is_file():
                    fail(f"private participant missing: {absolute}")
                if sha(destination.read_bytes()) != digest:
                    fail(f"private participant drift: {absolute}")
                continue
            source = repo / source_rel
            raw = source.read_bytes()
            if sha(raw) != digest:
                fail(f"repo source does not match contract pin: {source_rel}")
            if destination.exists():
                mode = stat.S_IMODE(destination.stat().st_mode)
            elif "/bin/" in absolute or "/sbin/" in absolute:
                mode = 0o755
            else:
                mode = 0o644
            atomic_write(destination, raw, mode)

    # Verify every installed participant now matches the contract exactly.
    for name, spec in contract["participants"].items():
        for absolute, digest in spec["installed"].items():
            destination = installed_path(prefix, absolute)
            if sha(destination.read_bytes()) != digest:
                fail(f"installed participant source drift after refresh: {absolute}")

    contract_raw = canonical(contract)
    atomic_write(contract_path, contract_raw, 0o644)

    # Regenerate attestation identities; preserve reviewed evidence fields.
    new_attestation = dict(attestation)
    new_attestation["contract_sha256"] = sha(contract_raw)
    new_participants = {}
    for name, spec in contract["participants"].items():
        observed = dict(attestation["participants"][name])
        if observed.get("status") != spec["status"]:
            fail(f"attestation status drift for {name}")
        observed["source_identity_sha256"] = sha(canonical(spec["installed"]))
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
    args = parser.parse_args()
    try:
        if os.geteuid() != 0 and args.prefix == "/":
            fail("participant refresh must run as root")
        print(refresh(Path(args.repo), Path(args.prefix)))
    except (RefreshError, OSError) as exc:
        print(f"REPLACEMENT_PARTICIPANT_REFRESH=FAIL error={exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
