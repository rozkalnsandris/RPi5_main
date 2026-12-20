from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping

from .github_app_auth import (
    AppAuthError,
    DryRunAppConfig,
    GitHubAppInstallationTokenProvider,
    load_dry_run_config,
)
from .transport import (
    GitHubHttpsSender,
    GitHubRestClient,
    GitHubTransportError,
    InstallationToken,
    InstallationTokenProvider,
    PersistentETagStore,
)

STATUS_SCHEMA = "rozkalns.deploy-executor-p8-status.v1"
MAX_OPEN_ISSUES = 100
REGISTRY_ROOT_FIELDS = frozenset({"schema_version", "execution_enabled", "operations"})
AUTH_STAGES = frozenset({
    "preflight", "credential", "provider", "clock", "signer", "installation_probe",
    "installation_validation", "mint", "mint_clock", "token_validation",
})
AUTH_REASONS = frozenset({
    "validation", "http_status", "response", "network", "identity",
    "scope", "permissions", "expiry_missing", "expiry_invalid", "expiry_timezone",
    "expiry_too_short", "expiry_too_long", "unexpected",
})


class P8PollerError(RuntimeError):
    pass


@dataclass(frozen=True, repr=False)
class _PollTokenProvider:
    """One opaque token, scoped to this poll_once invocation only."""

    token: InstallationToken

    def get_installation_token(self) -> InstallationToken:
        return self.token


def _render_auth_failure(exc: AppAuthError) -> str:
    stage = exc.p8_stage if type(exc.p8_stage) is str and exc.p8_stage in AUTH_STAGES else "preflight"
    reason = exc.p8_reason if type(exc.p8_reason) is str and exc.p8_reason in AUTH_REASONS else "unexpected"
    status = exc.p8_http_status
    suffix = f" http_status={status}" if type(status) is int and 100 <= status <= 599 else ""
    return f"DEPLOY_EXECUTOR_P8=FAIL error_class=AppAuthError auth_stage={stage} auth_reason={reason}{suffix}"


@dataclass(frozen=True)
class PollResult:
    result: str
    authenticated: bool
    repository_id: int
    candidate_count: int | None
    mutation_dispatch_enabled: bool
    production_mutation_started: bool


def _atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("utf-8")
    fd, temp_path = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass


def _validate_state_dir(path: str | Path) -> Path:
    state = Path(path)
    if not state.is_absolute():
        raise P8PollerError("state directory must be absolute")
    try:
        info = state.lstat()
    except FileNotFoundError as exc:
        raise P8PollerError("state directory is missing; systemd StateDirectory must create it") from exc
    if not state.is_dir() or state.is_symlink():
        raise P8PollerError("state directory must be a real directory")
    if info.st_mode & 0o077:
        raise P8PollerError("state directory must not be group/world accessible")
    return state


def _validate_repository(payload: Any, config: DryRunAppConfig) -> None:
    if type(payload) is not dict:
        raise P8PollerError("authorization repository response is not an object")
    if payload.get("id") != config.authorization_repository_id:
        raise P8PollerError("authorization repository id drifted")
    if payload.get("full_name") != config.authorization_repository:
        raise P8PollerError("authorization repository name drifted")


def _validate_registry_gate(path: str | Path) -> None:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise P8PollerError("production registry could not be read") from exc
    if type(raw) is not dict:
        raise P8PollerError("production registry root must be an object")
    if set(raw) != REGISTRY_ROOT_FIELDS:
        raise P8PollerError("production registry root schema drifted")
    if type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
        raise P8PollerError("production registry schema version is unsupported")
    if raw["execution_enabled"] is not False:
        raise P8PollerError("P8 requires an execution-disabled production registry")
    # Deliberately do not inspect raw["operations"]. P8 must not normalize,
    # select, dispatch, preflight or apply any registry operation entry.


def _candidate_count(value: Any, prefix: str) -> int:
    if type(value) is not list:
        raise P8PollerError("open issue poll returned a non-array payload")
    count = 0
    for row in value:
        if type(row) is not dict:
            raise P8PollerError("open issue poll contains malformed item")
        if "pull_request" in row:
            continue
        title = row.get("title")
        if type(title) is str and title.startswith(prefix):
            count += 1
    return count


def poll_once(
    *,
    config_path: str | Path,
    registry_path: str | Path,
    state_dir: str | Path,
    credential_path: str | Path,
    token_provider: InstallationTokenProvider | None = None,
    sender: GitHubHttpsSender | None = None,
) -> PollResult:
    config = load_dry_run_config(config_path)
    if config.mutation_dispatch_enabled or config.result_writer_enabled:
        raise P8PollerError("P8 configuration unexpectedly enables a write path")

    _validate_registry_gate(registry_path)

    state = _validate_state_dir(state_dir)
    try:
        provider = token_provider if token_provider is not None else GitHubAppInstallationTokenProvider(
            config=config,
            private_key=credential_path,
        )
    except AppAuthError as exc:
        exc.p8_stage = "credential"
        raise
    etag_store = PersistentETagStore(state / "etag-cache.json")
    try:
        # Mint once per one-shot. The client still validates token format and
        # expiry on every request; a failure never refreshes or retries it.
        token = provider.get_installation_token()
    except AppAuthError:
        raise
    except Exception:
        raise AppAuthError(
            "installation token provider failed", stage="provider", reason="unexpected"
        ) from None
    client = GitHubRestClient(
        token_provider=_PollTokenProvider(token),
        sender=sender or GitHubHttpsSender(),
        etag_store=etag_store,
        max_transport_attempts=1,
    )

    repository = client.get_json(f"/repos/{config.authorization_repository}")
    _validate_repository(repository.value, config)

    query = (
        f"/repos/{config.authorization_repository}/issues"
        "?state=open&per_page=100&sort=created&direction=desc"
    )
    response = client.conditional_get_json(query)
    if response.next_url is not None:
        raise P8PollerError(
            f"open issue set exceeds P8 bounded first page of {MAX_OPEN_ISSUES}"
        )

    if response.not_modified:
        result = PollResult(
            result="POLL_NOT_MODIFIED",
            authenticated=True,
            repository_id=config.authorization_repository_id,
            candidate_count=None,
            mutation_dispatch_enabled=False,
            production_mutation_started=False,
        )
    else:
        result = PollResult(
            result="POLL_OK",
            authenticated=True,
            repository_id=config.authorization_repository_id,
            candidate_count=_candidate_count(response.value, config.issue_title_prefix),
            mutation_dispatch_enabled=False,
            production_mutation_started=False,
        )

    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    _atomic_json(
        state / "status.json",
        {
            "schema": STATUS_SCHEMA,
            "timestamp": timestamp,
            "result": result.result,
            "authenticated": result.authenticated,
            "authorization_repository": config.authorization_repository,
            "authorization_repository_id": result.repository_id,
            "candidate_count": result.candidate_count,
            "mutation_dispatch_enabled": False,
            "result_writer_enabled": False,
            "production_mutation_started": False,
        },
    )
    return result


def render_status(result: PollResult) -> str:
    candidate = "unchanged" if result.candidate_count is None else str(result.candidate_count)
    return (
        "DEPLOY_EXECUTOR_P8="
        f"{result.result} authenticated=true candidates={candidate} "
        "mutation_dispatch=false production_mutation_started=false"
    )


def run(
    *,
    config_path: str | Path,
    registry_path: str | Path,
    state_dir: str | Path,
    credential_path: str | Path,
) -> int:
    try:
        result = poll_once(
            config_path=config_path,
            registry_path=registry_path,
            state_dir=state_dir,
            credential_path=credential_path,
        )
    except AppAuthError as exc:
        print(_render_auth_failure(exc))
        return 1
    except (GitHubTransportError, P8PollerError) as exc:
        print(f"DEPLOY_EXECUTOR_P8=FAIL error_class={type(exc).__name__}")
        return 1
    print(render_status(result))
    return 0
