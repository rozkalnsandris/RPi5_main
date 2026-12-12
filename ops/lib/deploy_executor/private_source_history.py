"""Source-only private history adapter; reuse the existing P9 source App.

The binding must come from independently reviewed host-side configuration.
No production factory loads it. History alone does not prove CI/image provenance.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .github_app_auth import https_json_request, require_private_key
from .p9_source_auth import (
    OWNER_LOGIN, SOURCE_REPOSITORIES, P9SourceAuthError,
    P9SourceInstallationTokenProvider, _headers,
)


@dataclass(frozen=True)
class ReviewedPrivateSource:
    target_alias: str
    repository: str
    repository_id: int


def _check_binding(target, binding: ReviewedPrivateSource) -> None:
    if (type(binding) is not ReviewedPrivateSource
            or type(binding.repository_id) is not int or binding.repository_id <= 0
            or type(binding.repository) is not str
            or re.fullmatch(re.escape(OWNER_LOGIN) + r"/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", binding.repository) is None
            or binding.repository.lower().endswith(".git")
            or binding.repository in SOURCE_REPOSITORIES
            or type(binding.target_alias) is not str
            or re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", binding.target_alias) is None
            or target.registry_pull_profile != "private-read-only"
            or target.consumer_repository != binding.repository
            or target.target_alias != binding.target_alias):
        raise P9SourceAuthError("private source binding mismatch")


def _git(repo: Path, args: list[str], env: dict[str, str], *, discard: bool = False) -> bytes:
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(repo), *args],
            env=env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL if discard else subprocess.PIPE,
            check=True, timeout=180 if args[0] == "fetch" else 60,
        )
        return result.stdout or b""
    except (OSError, subprocess.SubprocessError):
        raise P9SourceAuthError("private source history acquisition failed") from None


class PrivateSourceInstallationTokenProvider(P9SourceInstallationTokenProvider):
    """Use the pinned P9 mint flow without changing its existing allowlist.

    This source-only constructor accepts only an independently reviewed binding;
    it does not grant GitHub installation membership or register a runtime target.
    """

    def __init__(self, *, target, binding: ReviewedPrivateSource, private_key,
                 requester=https_json_request, signer=None):
        _check_binding(target, binding)
        self.binding = binding
        self.repository = binding.repository
        self.repository_id = binding.repository_id
        self.private_key = require_private_key(private_key)
        if self.private_key.stat().st_uid != os.geteuid():
            raise P9SourceAuthError("source private key owner mismatch")
        self._requester = requester
        self.requester = self._strict_request
        self.signer = signer
        self._cached_token = None

    def _strict_request(self, method, path, headers, body):
        response = self._requester(method, path, headers, body)
        if method == "POST" and response.status == 201:
            rows = response.value.get("repositories") if type(response.value) is dict else None
            if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
                raise P9SourceAuthError("private source token scope is ambiguous")
        return response

    def get_installation_token(self):
        token = super().get_installation_token()
        if token.expires_at is None or token.expires_at <= datetime.now(timezone.utc) + timedelta(minutes=5):
            raise P9SourceAuthError("private source token has insufficient lifetime")
        return token

    @contextmanager
    def history(self, target, metadata):
        """Yield a full bare repository at exact main; never execute candidate code."""
        _check_binding(target, self.binding)
        candidate = target.private_candidate
        if (candidate is None or type(metadata.source_sha) is not str
                or re.fullmatch(r"[0-9a-f]{40}", metadata.source_sha) is None
                or metadata.source_sha != candidate.source_sha
                or metadata.digest != candidate.digest
                or metadata.shared_workflow_sha != target.shared_workflow_sha):
            raise P9SourceAuthError("private source candidate mismatch")
        token = self.get_installation_token()
        try:
            response = self.requester("GET", f"/repos/{self.repository}", _headers(token.value), None)
            row = response.value
            if (response.status != 200 or type(row) is not dict
                    or row.get("id") != self.repository_id or row.get("full_name") != self.repository
                    or row.get("private") is not True or row.get("visibility") != "private"
                    or row.get("default_branch") != "main"):
                raise ValueError()
        except Exception:
            raise P9SourceAuthError("private source repository identity not verified") from None

        with tempfile.TemporaryDirectory(prefix="simple-deploy-source-") as directory:
            repo = Path(directory) / "history.git"
            repo.mkdir(mode=0o700)
            env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
                   "HOME": directory, "XDG_CONFIG_HOME": directory,
                   "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                   "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
                   "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "https"}
            _git(repo, ["init", "--bare", "--template=", "--initial-branch=main"], env, discard=True)
            # Auth is process-local configuration for the fetch, never persisted
            # in argv, the remote URL, repository config or diagnostic output.
            basic = base64.b64encode(("x-access-token:" + token.value).encode("ascii")).decode("ascii")
            fetch_env = dict(env, GIT_CONFIG_COUNT="3", GIT_CONFIG_KEY_0="http.followRedirects",
                             GIT_CONFIG_VALUE_0="false", GIT_CONFIG_KEY_1="http.https://github.com/.extraHeader",
                             GIT_CONFIG_VALUE_1="{}: {} {}".format("Authorization", "Basic", basic),
                             GIT_CONFIG_KEY_2="credential.helper", GIT_CONFIG_VALUE_2="")
            _git(repo, ["fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head",
                        "--no-auto-maintenance", "--", f"https://github.com/{self.repository}.git",
                        "refs/heads/main:refs/heads/main"], fetch_env, discard=True)
            if (_git(repo, ["rev-parse", "--verify", "HEAD^{commit}"], env).strip() != metadata.source_sha.encode("ascii")
                    or _git(repo, ["rev-parse", "--is-shallow-repository"], env).strip() != b"false"):
                raise P9SourceAuthError("private source main identity or history mismatch")
            _git(repo, ["rev-list", "--objects", "--missing=error", "HEAD"], env, discard=True)
            yield repo
