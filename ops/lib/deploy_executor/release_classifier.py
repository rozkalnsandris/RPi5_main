"""Source-only, fail-closed classification over a trusted full Git history.

The caller must supply independently verified runtime receipt and reviewed policy.
This module is not a receipt authenticator, publisher, or deployment executor.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

NO_DEPLOY = "NO_DEPLOY"
AUTO_DEPLOY_SAFE = "AUTO_DEPLOY_SAFE"
MANUAL_ROLLOUT_REQUIRED = "MANUAL_ROLLOUT_REQUIRED"
DB_HOST_APPLY_REQUIRED = "DB_HOST_APPLY_REQUIRED"
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
PATH = re.compile(r"[A-Za-z0-9._/-]+")
DB = re.compile(r"(^|[./_-])(db|database|schema|migration[s]?|sqlite|sql|data|backup|restore)([./_-]|$)", re.I)
SENSITIVE = re.compile(r"(^|[./_-])(secret[s]?|credential[s]?|token[s]?|auth|jwks|access|permission[s]?|network|cloudflare|dns|deploy|deployment|compose|dockerfile|policy|systemd|host|trust|cleanup|delete|requirements|lock|lockfile)([./_-]|$)", re.I)


@dataclass(frozen=True)
class Identity:
    repository: str
    target: str
    source_sha: str
    digest: str


@dataclass(frozen=True)
class DeployedReceipt:
    identity: Identity
    result: str


@dataclass(frozen=True)
class ReviewedPolicy:
    repository: str
    target: str
    # Exact paths only; no globs or candidate-owned manifest.
    ordinary_paths: tuple[str, ...]
    documentation_paths: tuple[str, ...]

    def digest(self) -> str:
        value = {"repository": self.repository, "target": self.target,
                 "ordinary_paths": sorted(self.ordinary_paths),
                 "documentation_paths": sorted(self.documentation_paths)}
        return "sha256:" + hashlib.sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


@dataclass(frozen=True)
class Classification:
    classification: str
    reason: str
    baseline: Identity
    candidate: Identity
    policy_digest: str


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _path(raw: bytes) -> str:
    name = raw.decode("utf-8", errors="strict")
    _check(PATH.fullmatch(name) is not None
           and all(part not in ("", ".", "..") for part in name.split("/")),
           "ambiguous path")
    return name


def _git(repo: Path, *args: str) -> bytes:
    # Ignore ambient Git overrides and replacement objects. The checkout itself
    # is prepared by trusted integration; never run candidate code here.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=True, timeout=60,
    ).stdout


def _changes(repo: Path, parent: str, commit: str):
    raw = _git(repo, "diff-tree", "--no-commit-id", "-r", "--raw",
               "--no-renames", "--no-abbrev", "--no-ext-diff",
               "--ignore-submodules=none", "-z", parent, commit, "--")
    if not raw:
        return
    _check(raw.endswith(b"\0"), "truncated diff")
    fields = raw[:-1].split(b"\0")
    _check(len(fields) % 2 == 0, "malformed diff")
    for header, path in zip(fields[::2], fields[1::2]):
        match = re.fullmatch(rb":([0-7]{6}) ([0-7]{6}) [0-9a-f]{40} [0-9a-f]{40} ([AMDT])", header)
        _check(match is not None, "ambiguous diff record")
        old, new, status = match.groups()
        regular = all(mode in (b"000000", b"100644") for mode in (old, new))
        yield _path(path), regular and status != b"T"


def classify(repo: Path, *, receipt: DeployedReceipt,
             expected_baseline: Identity, candidate: Identity,
             expected_candidate: Identity, policy: ReviewedPolicy,
             expected_policy_digest: str) -> Classification:
    """Return a bound decision; all invalid evidence is manual, never auto.

    expected_* and policy are independently trusted inputs, not values obtained
    from the candidate. A matching string alone cannot authenticate a receipt.
    """
    def result(kind: str, reason: str) -> Classification:
        return Classification(kind, reason, expected_baseline,
                              expected_candidate, expected_policy_digest)

    try:
        _check(receipt.result == "SUCCEEDED" and receipt.identity == expected_baseline,
               "unverified or mismatched deployed receipt")
        _check(candidate == expected_candidate, "candidate identity mismatch")
        for identity in (expected_baseline, candidate):
            _check(identity.repository == policy.repository and identity.target == policy.target
                   and bool(identity.repository) and bool(identity.target)
                   and SHA.fullmatch(identity.source_sha) is not None
                   and DIGEST.fullmatch(identity.digest) is not None, "invalid target or identity")
        _check(policy.digest() == expected_policy_digest, "reviewed policy mismatch")
        ordinary = set(policy.ordinary_paths)
        docs = set(policy.documentation_paths)
        _check(not ordinary & docs, "overlapping policy paths")
        for path in ordinary | docs:
            _path(path.encode("utf-8"))

        _check(_git(repo, "rev-parse", "--is-shallow-repository").strip() == b"false",
               "shallow history")
        graft = Path(os.fsdecode(_git(repo, "rev-parse", "--path-format=absolute",
                                      "--git-path", "info/grafts").strip()))
        _check(not graft.exists(), "grafted history")
        baseline, head = expected_baseline.source_sha, candidate.source_sha
        for sha in (baseline, head):
            _check(_git(repo, "cat-file", "-t", sha).strip() == b"commit", "not an exact commit")
        _check(_git(repo, "rev-parse", "HEAD").strip().decode() == head, "checkout identity mismatch")
        _git(repo, "merge-base", "--is-ancestor", baseline, head)
        # Missing history/trees/blobs and partial-clone omissions fail closed.
        _git(repo, "rev-list", "--objects", "--missing=error", baseline, head)
        commits = _git(repo, "rev-list", "--parents", baseline + ".." + head).decode("ascii").splitlines()
        kind = NO_DEPLOY
        for line in commits:
            commit, *parents = line.split()
            _check(SHA.fullmatch(commit) is not None and parents
                   and all(SHA.fullmatch(p) for p in parents), "incomplete commit ancestry")
            # Every parent edge, including merge resolution and reverted history.
            for parent in parents:
                for path, regular in _changes(repo, parent, commit):
                    if DB.search(path):
                        kind = DB_HOST_APPLY_REQUIRED
                    elif kind == DB_HOST_APPLY_REQUIRED:
                        continue
                    elif (not regular or path.startswith(".") or SENSITIVE.search(path)
                          or path not in ordinary | docs):
                        kind = MANUAL_ROLLOUT_REQUIRED
                    elif path in ordinary and kind == NO_DEPLOY:
                        kind = AUTO_DEPLOY_SAFE
        return result(kind, "complete range classified")
    except (ValueError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        # Do not log private repository paths, Git stderr, or receipt data.
        return result(MANUAL_ROLLOUT_REQUIRED, "invalid or incomplete trusted evidence")
