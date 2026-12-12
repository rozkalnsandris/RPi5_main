from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import tempfile
from typing import Any, Iterator, Mapping, Protocol, Sequence
from urllib import request as urllib_request
from urllib.parse import urlsplit

REGISTRY_SCHEMA = "rozkalns.rpi5-main.simple-deploy.targets.v1"
IDENTITY_SCHEMA = "rozkalns.rpi5-main.simple-deploy.identity.v1"
RECEIPT_SCHEMA = "rozkalns.rpi5-main.simple-deploy.receipt.v1"
STATUS_SCHEMA = "rozkalns.rpi5-main.simple-deploy.status.v1"
HOST_CONTRACT = "SIMPLE_DEPLOY_HOST_V1"
HOST_REPOSITORY = "rozkalnsandris/RPi5_main"
SHARED_WORKFLOW_REPOSITORY = "rozkalnsandris/ops-workflows"
ARCHITECTURE = "linux/arm64"
PRODUCTION_TAG = "production"

PRODUCTION_REGISTRY_PATH = Path("/etc/rozkalns-simple-deployer/targets.json")
PRODUCTION_IDENTITY_PATH = Path("/etc/rozkalns-simple-deployer/identity.json")
PRODUCTION_COMPOSE_ROOT = Path("/etc/rozkalns-simple-deployer/compose")
PRODUCTION_STATE_ROOT = Path("/var/lib/rozkalns-simple-deployer")
PRIVATE_REGISTRY_AUTH_ROOT = Path("/etc/rozkalns-simple-deployer/registry-auth")

POINTER_TIMEOUT_SECONDS = 30
IMAGE_METADATA_TIMEOUT_SECONDS = 30
PULL_TIMEOUT_SECONDS = 300
HEALTH_TIMEOUT_SECONDS = 5
COMMAND_GRACE_SECONDS = 30

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
IDENTIFIER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
IMAGE_RE = re.compile(r"^ghcr\.io/[a-z0-9][a-z0-9._-]{0,99}/[a-z0-9][a-z0-9._-]{0,99}$")
COMPOSE_FILE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,119}\.ya?ml$")
CONTAINER_ID_RE = re.compile(r"^[0-9a-f]{12,64}$")

FORBIDDEN_OPERATIONS = (
    "database-schema-data-mutation",
    "destructive-recovery",
    "secrets-credentials-permissions",
    "cloudflare-dns-network",
    "private-provider-activation",
    "unrelated-host-control",
)
PULL_PROFILES = frozenset({"public-anonymous-pull", "private-read-only"})
READINESS_STATES = frozenset({"required", "not-applicable"})

ROOT_KEYS = frozenset({"schema", "schema_version", "execution_enabled", "targets"})
TARGET_KEYS = frozenset({
    "target_alias",
    "consumer_repository",
    "image",
    "architecture",
    "shared_workflow_sha",
    "compose",
    "health",
    "wait_timeout_seconds",
    "receipt_name",
    "persistent_volumes",
    "registry_pull_profile",
    "forbidden_operations",
})
COMPOSE_KEYS = frozenset({"project", "file", "file_sha256", "service"})
HEALTH_KEYS = frozenset({"liveness_url", "readiness_state", "readiness_url"})
IDENTITY_KEYS = frozenset({"schema", "repository", "source_sha"})


POINTER_FAILURE_CLASSES = frozenset({
    "BUILDX_PLUGIN_UNAVAILABLE",
    "TLS_FAILURE",
    "DNS_FAILURE",
    "REGISTRY_AUTH_FAILURE",
    "MANIFEST_UNAVAILABLE",
    "NETWORK_FAILURE",
    "COMMAND_TIMEOUT",
    "COMMAND_UNAVAILABLE",
    "OUTPUT_DECODE_FAILURE",
    "UNCLASSIFIED",
})


class SimpleDeployError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        mutation_started: bool = False,
        failure_class: str | None = None,
    ):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.mutation_started = mutation_started
        # Diagnostics contain a fixed class only; never retain command stderr.
        self.failure_class = (
            failure_class if failure_class in POINTER_FAILURE_CLASSES else None
        )


class LockBusy(SimpleDeployError):
    def __init__(self) -> None:
        super().__init__("TARGET_BUSY", "another reconciliation already owns this target")


def _fail(
    code: str, message: str, *, mutation_started: bool = False,
    failure_class: str | None = None,
) -> None:
    raise SimpleDeployError(
        code, message, mutation_started=mutation_started, failure_class=failure_class
    )


def _exact_keys(value: Mapping[str, Any], expected: frozenset[str], where: str) -> None:
    actual = frozenset(value)
    if actual != expected:
        _fail(
            "REGISTRY_SCHEMA",
            f"{where} keys mismatch; missing={sorted(expected - actual)}, extra={sorted(actual - expected)}",
        )


def _required_string(
    value: Any,
    where: str,
    *,
    max_len: int = 256,
    pattern: re.Pattern[str] | None = None,
) -> str:
    if type(value) is not str or not value or len(value) > max_len:
        _fail("REGISTRY_SCHEMA", f"{where} must be a non-empty string <= {max_len} chars")
    if pattern is not None and pattern.fullmatch(value) is None:
        _fail("REGISTRY_SCHEMA", f"{where} has invalid format")
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(131072), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _validate_loopback_url(value: Any, where: str) -> str:
    text = _required_string(value, where, max_len=512)
    parsed = urlsplit(text)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
        _fail("REGISTRY_POLICY", f"{where} must use fixed http://127.0.0.1 loopback")
    if parsed.username is not None or parsed.password is not None:
        _fail("REGISTRY_POLICY", f"{where} must not contain credentials")
    if parsed.query or parsed.fragment:
        _fail("REGISTRY_POLICY", f"{where} must not contain query or fragment")
    try:
        port = parsed.port
    except ValueError as exc:
        raise SimpleDeployError("REGISTRY_POLICY", f"{where} has invalid port") from exc
    if port is None or not 1 <= port <= 65535:
        _fail("REGISTRY_POLICY", f"{where} must include a bounded loopback port")
    if not parsed.path.startswith("/"):
        _fail("REGISTRY_POLICY", f"{where} must contain an absolute HTTP path")
    return text


def _validate_unix_health_url(value: Any, where: str) -> str:
    text = _required_string(value, where, max_len=512)
    # This URL supplies only an HTTP path; no TCP connection or redirect is used.
    if re.fullmatch(r"http://localhost/[A-Za-z0-9._~/-]*", text) is None:
        _fail("REGISTRY_POLICY", "Unix health URL must be a fixed localhost path")
    return text


def _private_expiry(value: str) -> datetime:
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None:
            raise ValueError()
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        _fail("PRIVATE_AUTH_INVALID", "credential expiry must be a finite UTC timestamp")


def _expected_image(repository: str) -> str:
    owner, name = repository.split("/", 1)
    return f"ghcr.io/{owner.lower()}/{name.lower()}"


@dataclass(frozen=True)
class ComposeSpec:
    project: str
    file: str
    file_sha256: str
    service: str


@dataclass(frozen=True)
class HealthSpec:
    liveness_url: str
    readiness_state: str
    readiness_url: str | None
    unix_socket: str | None = None


@dataclass(frozen=True)
class PrivateCandidateSpec:
    digest: str
    source_sha: str
    credential_expires_at: str


@dataclass(frozen=True)
class TargetSpec:
    target_alias: str
    consumer_repository: str
    image: str
    architecture: str
    shared_workflow_sha: str
    compose: ComposeSpec
    health: HealthSpec
    wait_timeout_seconds: int
    receipt_name: str
    persistent_volumes: tuple[str, ...]
    registry_pull_profile: str
    forbidden_operations: tuple[str, ...]
    origin_counting: Mapping[str, Any] | None = None
    private_candidate: PrivateCandidateSpec | None = None


@dataclass(frozen=True)
class TargetRegistry:
    execution_enabled: bool
    targets: tuple[TargetSpec, ...]

    def get(self, target_alias: str) -> TargetSpec:
        matches = [target for target in self.targets if target.target_alias == target_alias]
        if not matches:
            _fail("UNKNOWN_TARGET", "target alias is not present in the reviewed static registry")
        if len(matches) != 1:
            _fail("AMBIGUOUS_TARGET", "target alias appears more than once")
        return matches[0]


@dataclass(frozen=True)
class DeployerIdentity:
    source_sha: str


# Explicitly opt-in; no production registry entry is enabled by this source.
ORIGIN_TARGET = "coloring-pages-public-rpi5"
ORIGIN_REPOSITORY = "rozkalnsandris/coloring-pages"
ORIGIN_IMAGE = "ghcr.io/rozkalnsandris/coloring-pages-origin"
ORIGIN_RECIPE_SHA = "8d0de541e03f2db1196fb89569d549fb2294abfb"
ORIGIN_BASE_COMPOSE_SHA256 = "142c30bdd1080de90360f287e5b6fae27611c535caef0a41a09a998528bcbbc2"
ORIGIN_SOCKET = "/run/ausmalwiese-pageview"
ORIGIN_PROFILE_KEYS = frozenset({
    "schema", "application_source_sha", "base_digest", "base_platform_digest", "recipe_source_sha",
    "derivative_digest", "architecture", "socket_group", "provenance_sha256",
    "peer_evidence_sha256",
})


def origin_profile_sha256(profile: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_origin_profile(value: Any) -> dict[str, Any]:
    def invalid() -> None:
        _fail("ORIGIN_PROFILE_INVALID", "reviewed origin profile identity is invalid")
    if type(value) is not dict or frozenset(value) != ORIGIN_PROFILE_KEYS:
        invalid()
    if (value["schema"] != "rozkalns.coloring-pages.origin-profile.v1"
            or value["architecture"] != ARCHITECTURE
            or value["recipe_source_sha"] != ORIGIN_RECIPE_SHA):
        invalid()
    if type(value["application_source_sha"]) is not str or not SHA1_RE.fullmatch(value["application_source_sha"]):
        invalid()
    for key in ("base_digest", "base_platform_digest", "derivative_digest"):
        if type(value[key]) is not str or not DIGEST_RE.fullmatch(value[key]):
            invalid()
    if value["base_digest"] == value["derivative_digest"]:
        invalid()
    for key in ("provenance_sha256", "peer_evidence_sha256"):
        if type(value[key]) is not str or not re.fullmatch(r"[0-9a-f]{64}", value[key]):
            invalid()
    group = value["socket_group"]
    if (type(group) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}", group)
            or int(group) > 4294967294):
        invalid()
    return dict(value)


def render_origin_compose(profile: Mapping[str, Any]) -> bytes:
    profile = validate_origin_profile(profile)
    # Full trusted adapter, not an unobserved overlay. Only four service fields
    # differ from the hash-bound default: image, platform, group_add, volumes.
    service = {
        "image": f"{ORIGIN_IMAGE}@{profile['derivative_digest']}",
        "platform": ARCHITECTURE,
        "group_add": [profile["socket_group"]],
        "ports": ["127.0.0.1:9191:8080"],
        "volumes": [
            {"type": "bind", "source": "/srv/coloring-pages-content/public",
             "target": "/var/lib/coloring-pages/public", "read_only": True,
             "bind": {"create_host_path": False}},
            {"type": "bind", "source": ORIGIN_SOCKET, "target": ORIGIN_SOCKET,
             "read_only": True, "bind": {"create_host_path": False}},
        ],
        "read_only": True, "tmpfs": ["/tmp"],
        "security_opt": ["no-new-privileges:true"], "cap_drop": ["ALL"],
        "healthcheck": {
            "test": ["CMD", "wget", "--quiet", "--output-document=-", "http://127.0.0.1:8080/ready"],
            "interval": "30s", "timeout": "5s", "retries": 3, "start_period": "10s",
        },
        "restart": "unless-stopped",
    }
    return (json.dumps({"services": {"coloring-pages": service}}, sort_keys=True, indent=2) + "\n").encode()


def validate_origin_metadata(value: Any, profile: Mapping[str, Any], shared_sha: str, *, derivative: bool) -> None:
    if type(value) is not dict or value.get("os") != "linux" or value.get("architecture") != "arm64":
        _fail("ORIGIN_METADATA_INVALID", "origin image architecture mismatch")
    config = value.get("config")
    labels = config.get("Labels") if type(config) is dict else None
    expected = {
        "org.opencontainers.image.revision": profile["application_source_sha"],
        "io.rozkalns.simple-deploy.target": ORIGIN_TARGET,
        "io.rozkalns.simple-deploy.shared-revision": shared_sha,
    }
    if type(config) is not dict:
        _fail("ORIGIN_METADATA_INVALID", "origin image configuration missing")
    if derivative:
        expected.update({
            "io.rozkalns.origin.base-digest": profile["base_digest"],
            "io.rozkalns.origin.recipe-revision": profile["recipe_source_sha"],
        })
        if (config.get("User") != "101" or config.get("Entrypoint") != ["nginx"]
                or config.get("Cmd") != ["-c", "/etc/nginx/nginx-origin.conf", "-g", "daemon off;"]):
            _fail("ORIGIN_METADATA_INVALID", "origin image command/user mismatch")
    if type(labels) is not dict or any(labels.get(k) != v for k, v in expected.items()):
        _fail("ORIGIN_METADATA_INVALID", "origin image provenance labels mismatch")


def _parse_target(value: Any, index: int) -> TargetSpec:
    where = f"targets[{index}]"
    if type(value) is not dict:
        _fail("REGISTRY_SCHEMA", f"{where} must be an object")
    keys = TARGET_KEYS | ({"origin_counting", "private_candidate"} & value.keys())
    _exact_keys(value, keys, where)

    alias = _required_string(value["target_alias"], f"{where}.target_alias", max_len=64, pattern=IDENTIFIER_RE)
    repository = _required_string(
        value["consumer_repository"], f"{where}.consumer_repository", max_len=201, pattern=REPOSITORY_RE
    )
    image = _required_string(value["image"], f"{where}.image", max_len=220, pattern=IMAGE_RE)
    if image != _expected_image(repository):
        _fail("REGISTRY_POLICY", f"{where}.image must be caller-bound to consumer_repository")
    if value["architecture"] != ARCHITECTURE:
        _fail("REGISTRY_POLICY", f"{where}.architecture must be {ARCHITECTURE}")
    shared_sha = _required_string(
        value["shared_workflow_sha"], f"{where}.shared_workflow_sha", max_len=40, pattern=SHA1_RE
    )

    compose = value["compose"]
    if type(compose) is not dict:
        _fail("REGISTRY_SCHEMA", f"{where}.compose must be an object")
    _exact_keys(compose, COMPOSE_KEYS, f"{where}.compose")
    project = _required_string(compose["project"], f"{where}.compose.project", max_len=64, pattern=IDENTIFIER_RE)
    compose_file = _required_string(
        compose["file"], f"{where}.compose.file", max_len=128, pattern=COMPOSE_FILE_RE
    )
    file_sha256 = _required_string(compose["file_sha256"], f"{where}.compose.file_sha256", max_len=64)
    if re.fullmatch(r"[0-9a-f]{64}", file_sha256) is None:
        _fail("REGISTRY_SCHEMA", f"{where}.compose.file_sha256 must be lowercase SHA-256 hex")
    service = _required_string(compose["service"], f"{where}.compose.service", max_len=64, pattern=IDENTIFIER_RE)

    health = value["health"]
    if type(health) is not dict:
        _fail("REGISTRY_SCHEMA", f"{where}.health must be an object")
    _exact_keys(health, HEALTH_KEYS | ({"unix_socket"} & health.keys()), f"{where}.health")
    socket_path = health.get("unix_socket")
    if "unix_socket" in health:
        if value["registry_pull_profile"] != "private-read-only":
            _fail("REGISTRY_POLICY", "Unix socket health requires private target profile")
        if type(socket_path) is not str or re.fullmatch(
                r"/(?:var/lib|run)/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)+[A-Za-z0-9_-][A-Za-z0-9_.-]*[.]sock", socket_path
        ) is None or len(socket_path.encode("ascii")) > 100:
            _fail("REGISTRY_POLICY", "Unix socket path must be a fixed local socket")
    validate_health_url = _validate_unix_health_url if socket_path else _validate_loopback_url
    liveness_url = validate_health_url(health["liveness_url"], f"{where}.health.liveness_url")
    readiness_state = _required_string(health["readiness_state"], f"{where}.health.readiness_state", max_len=32)
    if readiness_state not in READINESS_STATES:
        _fail("REGISTRY_POLICY", f"{where}.health.readiness_state is unsupported")
    raw_readiness_url = health["readiness_url"]
    if readiness_state == "required":
        readiness_url = validate_health_url(raw_readiness_url, f"{where}.health.readiness_url")
    else:
        if raw_readiness_url is not None:
            _fail("REGISTRY_POLICY", f"{where}.health.readiness_url must be null when not-applicable")
        readiness_url = None

    wait_timeout = value["wait_timeout_seconds"]
    if type(wait_timeout) is not int or not 10 <= wait_timeout <= 300:
        _fail("REGISTRY_POLICY", f"{where}.wait_timeout_seconds must be 10..300")

    receipt_name = _required_string(value["receipt_name"], f"{where}.receipt_name", max_len=140)
    if receipt_name != f"{alias}.json":
        _fail("REGISTRY_POLICY", f"{where}.receipt_name must be exactly {alias}.json")

    volumes = value["persistent_volumes"]
    if type(volumes) is not list or len(volumes) > 32:
        _fail("REGISTRY_SCHEMA", f"{where}.persistent_volumes must be a list with <=32 entries")
    parsed_volumes: list[str] = []
    for volume_index, volume in enumerate(volumes):
        parsed_volumes.append(
            _required_string(
                volume,
                f"{where}.persistent_volumes[{volume_index}]",
                max_len=64,
                pattern=IDENTIFIER_RE,
            )
        )
    if len(parsed_volumes) != len(set(parsed_volumes)):
        _fail("REGISTRY_SCHEMA", f"{where}.persistent_volumes contains duplicates")

    pull_profile = _required_string(value["registry_pull_profile"], f"{where}.registry_pull_profile", max_len=32)
    if pull_profile not in PULL_PROFILES:
        _fail("REGISTRY_POLICY", f"{where}.registry_pull_profile is unsupported")

    candidate = None
    if "private_candidate" in value:
        raw = value["private_candidate"]
        if pull_profile != "private-read-only" or "origin_counting" in value or type(raw) is not dict:
            _fail("REGISTRY_POLICY", "private candidate requires exclusive private pull profile")
        _exact_keys(raw, frozenset({"digest", "source_sha", "credential_expires_at"}), "private_candidate")
        digest = _required_string(raw["digest"], "private_candidate.digest", max_len=71, pattern=DIGEST_RE)
        source = _required_string(raw["source_sha"], "private_candidate.source_sha", max_len=40, pattern=SHA1_RE)
        expires = _required_string(raw["credential_expires_at"], "private_candidate.credential_expires_at", max_len=20)
        _private_expiry(expires)
        candidate = PrivateCandidateSpec(digest, source, expires)

    forbidden = value["forbidden_operations"]
    if type(forbidden) is not list or tuple(forbidden) != FORBIDDEN_OPERATIONS:
        _fail("REGISTRY_POLICY", f"{where}.forbidden_operations must equal the fixed SIMPLE-DEPLOY exclusion list")

    origin = None
    if "origin_counting" in value:
        origin = validate_origin_profile(value["origin_counting"])
        if (alias != ORIGIN_TARGET or repository != ORIGIN_REPOSITORY
                or project != "coloring-pages-public" or service != "coloring-pages"
                or compose_file != "coloring-pages-origin.json.yml"
                or file_sha256 != hashlib.sha256(render_origin_compose(origin)).hexdigest()
                or liveness_url != "http://127.0.0.1:9191/health"
                or readiness_url != "http://127.0.0.1:9191/ready"
                or wait_timeout != 180 or volumes != ["coloring_pages_content"]
                or pull_profile != "public-anonymous-pull"):
            _fail("ORIGIN_PROFILE_INVALID", "origin target binding mismatch")

    return TargetSpec(
        target_alias=alias,
        consumer_repository=repository,
        image=image,
        architecture=ARCHITECTURE,
        shared_workflow_sha=shared_sha,
        compose=ComposeSpec(project, compose_file, file_sha256, service),
        health=HealthSpec(liveness_url, readiness_state, readiness_url, socket_path),
        wait_timeout_seconds=wait_timeout,
        receipt_name=receipt_name,
        persistent_volumes=tuple(parsed_volumes),
        registry_pull_profile=pull_profile,
        forbidden_operations=FORBIDDEN_OPERATIONS,
        origin_counting=origin,
        private_candidate=candidate,
    )


def load_registry(path: str | Path) -> TargetRegistry:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SimpleDeployError("REGISTRY_READ", "target registry could not be read") from exc
    if type(raw) is not dict:
        _fail("REGISTRY_SCHEMA", "registry root must be an object")
    _exact_keys(raw, ROOT_KEYS, "registry")
    if raw["schema"] != REGISTRY_SCHEMA or raw["schema_version"] != 1:
        _fail("REGISTRY_SCHEMA", "registry schema identity/version mismatch")
    if type(raw["execution_enabled"]) is not bool:
        _fail("REGISTRY_SCHEMA", "registry.execution_enabled must be boolean")
    if type(raw["targets"]) is not list or len(raw["targets"]) > 64:
        _fail("REGISTRY_SCHEMA", "registry.targets must be a list with <=64 entries")
    targets = tuple(_parse_target(item, index) for index, item in enumerate(raw["targets"]))
    aliases = [target.target_alias for target in targets]
    if len(aliases) != len(set(aliases)):
        _fail("REGISTRY_SCHEMA", "target aliases must be unique")
    images = [target.image for target in targets]
    if len(images) != len(set(images)):
        _fail("REGISTRY_SCHEMA", "image identities must be unique across targets")
    return TargetRegistry(execution_enabled=raw["execution_enabled"], targets=targets)


def load_identity(path: str | Path) -> DeployerIdentity:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SimpleDeployError("IDENTITY_READ", "deployer identity could not be read") from exc
    if type(raw) is not dict:
        _fail("IDENTITY_SCHEMA", "identity root must be an object")
    if frozenset(raw) != IDENTITY_KEYS:
        _fail("IDENTITY_SCHEMA", "identity keys mismatch")
    if raw["schema"] != IDENTITY_SCHEMA or raw["repository"] != HOST_REPOSITORY:
        _fail("IDENTITY_SCHEMA", "identity schema or repository mismatch")
    source_sha = raw["source_sha"]
    if type(source_sha) is not str or SHA1_RE.fullmatch(source_sha) is None:
        _fail("IDENTITY_SCHEMA", "identity source_sha must be a full lowercase commit SHA")
    return DeployerIdentity(source_sha=source_sha)

@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    def run(self, argv: Sequence[str], *, timeout_seconds: int) -> CommandResult: ...


class HttpChecker(Protocol):
    def get(self, url: str, *, timeout_seconds: int) -> int: ...


class SubprocessCommandRunner:
    def __init__(self, *, state_root: Path, private_config: Path | None = None):
        self.state_root = state_root
        self.private_config = private_config
        self.docker_config = private_config if private_config is not None else state_root / "docker-anonymous"
        if private_config is None:
            self.docker_config.mkdir(parents=True, exist_ok=True, mode=0o700)

    def run(self, argv: Sequence[str], *, timeout_seconds: int) -> CommandResult:
        if not argv or any(type(item) is not str or not item for item in argv):
            _fail("COMMAND_CONTRACT", "command argv must contain only non-empty strings")
        env = {
            "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "HOME": str(self.state_root),
            "DOCKER_CONFIG": str(self.docker_config),
        }
        if self.private_config is not None:
            # The canary runner is remote metadata only, never Docker pull/up.
            if (len(argv) != 7 or list(argv[:4]) != ["docker", "buildx", "imagetools", "inspect"]
                    or not re.fullmatch(r"ghcr[.]io/[a-z0-9_.-]+/[a-z0-9_.-]+@sha256:[0-9a-f]{64}", argv[4])
                    or argv[5] != "--format" or argv[6] not in ("{{json .Manifest}}", "{{json .Image}}")):
                _fail("PRIVATE_COMMAND_INVALID", "private canary permits exact-digest metadata only")
            # No shared Buildx state or alternate HOME credential configuration.
            with tempfile.TemporaryDirectory(prefix="private-inspect-", dir=self.state_root) as isolated:
                env["HOME"] = isolated
                env["BUILDX_CONFIG"] = isolated
                return self._execute(argv, timeout_seconds, env)
        return self._execute(argv, timeout_seconds, env)

    def pull_private_candidate(self, target: TargetSpec) -> CommandResult:
        """Only the fixed reviewed digest, using the existing protected profile."""
        candidate = target.private_candidate
        if (candidate is None or self.private_config is None
                or target.registry_pull_profile != "private-read-only"
                or target.image != _expected_image(target.consumer_repository)
                or DIGEST_RE.fullmatch(candidate.digest) is None):
            _fail("PRIVATE_COMMAND_INVALID", "private pull requires the reviewed exact target")
        if self.private_config != _private_profile_config(PRIVATE_REGISTRY_AUTH_ROOT, target):
            _fail("PRIVATE_AUTH_INVALID", "private pull profile identity mismatch")
        with tempfile.TemporaryDirectory(prefix="private-pull-", dir=self.state_root) as isolated:
            env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                   "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": isolated,
                   "DOCKER_CONFIG": str(self.private_config), "BUILDX_CONFIG": isolated}
            return self._execute(["docker", "pull", "--platform", ARCHITECTURE,
                                  f"{target.image}@{candidate.digest}"], PULL_TIMEOUT_SECONDS, env)

    @staticmethod
    def _execute(argv: Sequence[str], timeout_seconds: int, env: Mapping[str, str]) -> CommandResult:
        try:
            completed = subprocess.run(
                list(argv),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="strict",
                timeout=timeout_seconds,
                env=env,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise SimpleDeployError(
                "COMMAND_FAILED", "command timed out", failure_class="COMMAND_TIMEOUT"
            ) from None
        except OSError:
            raise SimpleDeployError(
                "COMMAND_FAILED", "command unavailable", failure_class="COMMAND_UNAVAILABLE"
            ) from None
        except UnicodeError:
            raise SimpleDeployError(
                "COMMAND_FAILED", "command output invalid", failure_class="OUTPUT_DECODE_FAILURE"
            ) from None
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


def _private_profile_config(root: Path, target: TargetSpec, *, uid: int = 0, gid: int | None = None) -> Path:
    """Check only the installed, target-bound credential profile; never emit values."""
    candidate = target.private_candidate
    if candidate is None or target.registry_pull_profile != "private-read-only":
        _fail("PRIVATE_AUTH_NOT_ACTIVATED", "private candidate profile is not installed")
    if _private_expiry(candidate.credential_expires_at) <= datetime.now(timezone.utc):
        _fail("PRIVATE_AUTH_INVALID", "reviewed credential expiry has passed")
    group = os.getegid() if gid is None else gid
    directory = root / target.target_alias
    try:
        for path in (root, directory):
            info = path.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_gid != group
                    or stat.S_IMODE(info.st_mode) != 0o750):
                _fail("PRIVATE_AUTH_INVALID", "protected credential directory metadata mismatch")
        if {item.name for item in directory.iterdir()} != {"config.json"}:
            _fail("PRIVATE_AUTH_INVALID", "private credential directory contains unexpected entries")
        path = directory / "config.json"
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_gid != group
                or stat.S_IMODE(info.st_mode) != 0o640 or info.st_nlink != 1
                or not 1 <= info.st_size <= 16384):
            _fail("PRIVATE_AUTH_INVALID", "protected credential file metadata mismatch")
        # No credential helpers, secondary registries, proxy config or anonymous fallback.
        # The owner provisions and verifies account/package scope outside the executor.
        raw = json.loads(path.read_text(encoding="utf-8"))
        if (type(raw) is not dict or set(raw) != {"auths"}
                or type(raw["auths"]) is not dict or set(raw["auths"]) != {"ghcr.io"}):
            _fail("PRIVATE_AUTH_INVALID", "credential configuration is not isolated to GHCR")
        auth = raw["auths"]["ghcr.io"]
        if type(auth) is not dict or set(auth) != {"auth"} or type(auth["auth"]) is not str or not auth["auth"]:
            _fail("PRIVATE_AUTH_INVALID", "GHCR authentication entry missing")
    except (OSError, UnicodeError, json.JSONDecodeError):
        _fail("PRIVATE_AUTH_INVALID", "protected credential configuration unavailable")
    return directory


class UnixSocketHttpChecker:
    """Fixed local HTTP health request; never uses TCP or follows redirects."""

    def __init__(self, socket_path: str):
        self.socket_path = socket_path

    def get(self, url: str, *, timeout_seconds: int) -> int:
        _validate_unix_health_url(url, "health url")
        connection = http.client.HTTPConnection("localhost", timeout=timeout_seconds)
        try:
            path = Path(self.socket_path)
            for parent in path.parents:
                if parent.is_symlink():
                    _fail("HEALTH_FAILED", "socket parent may not be a symlink")
            if not stat.S_ISSOCK(path.lstat().st_mode):
                _fail("HEALTH_FAILED", "fixed health socket is unavailable")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as transport:
                transport.settimeout(timeout_seconds)
                transport.connect(self.socket_path)
                connection.sock = transport
                connection.request("GET", urlsplit(url).path, headers={"Host": "localhost", "Connection": "close"})
                response = connection.getresponse()
                try:
                    return int(response.status)
                finally:
                    response.close()
        except (OSError, http.client.HTTPException):
            _fail("HEALTH_FAILED", "Unix socket health request failed")
        finally:
            connection.close()


class LoopbackHttpChecker:
    def __init__(self) -> None:
        self._opener = urllib_request.build_opener(urllib_request.ProxyHandler({}))

    def get(self, url: str, *, timeout_seconds: int) -> int:
        _validate_loopback_url(url, "health url")
        req = urllib_request.Request(
            url,
            method="GET",
            headers={"User-Agent": "rozkalns-simple-deployer/1"},
        )
        try:
            with self._opener.open(req, timeout=timeout_seconds) as response:
                response.read(1)
                return int(response.status)
        except Exception as exc:
            raise SimpleDeployError("HEALTH_FAILED", "loopback health request failed", mutation_started=True) from exc


def _atomic_bytes(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def _atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    encoded = (json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")
    _atomic_bytes(path, encoded)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SimpleDeployError("STATE_INVALID", f"state file is unreadable: {path.name}") from exc


def _require_private_state_root(path: Path) -> None:
    if not path.is_absolute():
        _fail("STATE_INVALID", "state root must be absolute")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or path.is_symlink():
        _fail("STATE_INVALID", "state root must be a real directory")
    if info.st_mode & 0o077:
        _fail("STATE_INVALID", "state root must not be group/world accessible")


def _require_production_file(path: Path, *, mode_mask: int = 0o022) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise SimpleDeployError("INSTALLATION_INVALID", f"required file is missing: {path}") from exc
    if not stat.S_ISREG(info.st_mode) or path.is_symlink():
        _fail("INSTALLATION_INVALID", f"required file is not a real regular file: {path}")
    if info.st_uid != 0:
        _fail("INSTALLATION_INVALID", f"required file must be root-owned: {path}")
    if info.st_mode & mode_mask:
        _fail("INSTALLATION_INVALID", f"required file must not be group/world writable: {path}")


class StateStore:
    def __init__(self, root: Path):
        _require_private_state_root(root)
        self.root = root
        self.locks = root / "locks"
        self.receipts = root / "receipts"
        self.status = root / "status"
        self.overrides = root / "overrides"
        for path in (self.locks, self.receipts, self.status, self.overrides):
            path.mkdir(mode=0o700, exist_ok=True)

    @contextmanager
    def lock(self, target_alias: str) -> Iterator[None]:
        lock_path = self.locks / f"{target_alias}.lock"
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
        try:
            with os.fdopen(fd, "a+", encoding="utf-8") as handle:
                fd = -1
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise LockBusy() from exc
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            if fd >= 0:
                os.close(fd)

    def status_path(self, target_alias: str) -> Path:
        return self.status / f"{target_alias}.json"

    def receipt_path(self, receipt_name: str) -> Path:
        return self.receipts / receipt_name

    def override_path(self, target_alias: str) -> Path:
        return self.overrides / f"{target_alias}.yaml"

    def last_status(self, target_alias: str) -> Mapping[str, Any] | None:
        value = _read_json(self.status_path(target_alias))
        if value is None:
            return None
        if type(value) is not dict or value.get("schema") != STATUS_SCHEMA or value.get("target_alias") != target_alias:
            _fail("STATE_INVALID", "target status schema or identity mismatch")
        return value

    def last_success(self, target: TargetSpec) -> Mapping[str, Any] | None:
        value = _read_json(self.receipt_path(target.receipt_name))
        if value is None:
            return None
        if type(value) is not dict or value.get("schema") != RECEIPT_SCHEMA:
            _fail("STATE_INVALID", "success receipt schema mismatch")
        if value.get("target_alias") != target.target_alias or value.get("image") != target.image:
            _fail("STATE_INVALID", "success receipt target/image mismatch")
        digest = value.get("deployed_digest")
        if type(digest) is not str or DIGEST_RE.fullmatch(digest) is None:
            _fail("STATE_INVALID", "success receipt digest is invalid")
        return value

    def write_status(self, target_alias: str, payload: Mapping[str, Any]) -> None:
        body = {"schema": STATUS_SCHEMA, "target_alias": target_alias, **payload}
        _atomic_json(self.status_path(target_alias), body)

    def write_success(self, target: TargetSpec, payload: Mapping[str, Any]) -> None:
        body = {"schema": RECEIPT_SCHEMA, "target_alias": target.target_alias, **payload}
        _atomic_json(self.receipt_path(target.receipt_name), body)

    def write_override(self, target: TargetSpec, image_ref: str) -> Path:
        body = {
            "services": {
                target.compose.service: {
                    "image": image_ref,
                }
            }
        }
        path = self.override_path(target.target_alias)
        _atomic_bytes(path, (json.dumps(body, sort_keys=True, indent=2) + "\n").encode("utf-8"))
        return path


@dataclass(frozen=True)
class ImageMetadata:
    digest: str
    source_sha: str
    shared_workflow_sha: str


@dataclass(frozen=True)
class ReconcileResult:
    result: str
    target_alias: str | None
    desired_digest: str | None
    mutation_started: bool
    pointer_changed_during_attempt: bool | None
    release_classification: str | None = None


def _classify_pointer_stderr(stderr: str) -> str:
    """Classify a failed Buildx pointer lookup; do not preserve or print stderr."""
    if type(stderr) is not str:
        return "UNCLASSIFIED"
    # Bounded scan and conservative precedence; tokens, paths and URLs are
    # never emitted. An unrecognised diagnostic must not become an authority.
    lowered = stderr[:8192].lower()
    markers = (
        ("BUILDX_PLUGIN_UNAVAILABLE", (
            "'buildx' is not a docker command",
            'unknown command "buildx"',
            "docker-buildx: no such file or directory",
            "failed to fetch metadata for docker-buildx",
        )),
        ("TLS_FAILURE", (
            "x509:", "tls handshake", "certificate verify failed",
            "certificate signed by unknown authority",
        )),
        ("DNS_FAILURE", (
            "no such host", "temporary failure in name resolution",
            "server misbehaving", "name resolution failed",
        )),
        ("REGISTRY_AUTH_FAILURE", (
            "401 unauthorized", "403 forbidden", "authentication required",
            "insufficient_scope", "denied: requested access",
            "unauthorized: authentication",
        )),
        ("MANIFEST_UNAVAILABLE", (
            "manifest unknown", "manifest not found", "name unknown",
        )),
        ("NETWORK_FAILURE", (
            "i/o timeout", "context deadline exceeded",
            "connection refused", "no route to host",
            "network is unreachable", "connection reset by peer",
        )),
    )
    for failure_class, signals in markers:
        if any(signal in lowered for signal in signals):
            return failure_class
    return "UNCLASSIFIED"


def _run_required(
    runner: CommandRunner,
    argv: Sequence[str],
    *,
    timeout_seconds: int,
    code: str,
    mutation_started: bool,
) -> str:
    try:
        result = runner.run(argv, timeout_seconds=timeout_seconds)
    except SimpleDeployError as exc:
        raise SimpleDeployError(
            code,
            f"command transport failed: {argv[0]}",
            mutation_started=mutation_started,
            failure_class=(
                exc.failure_class or "UNCLASSIFIED"
                if code == "POINTER_RESOLUTION_FAILED" else None
            ),
        ) from None
    if result.returncode != 0:
        _fail(
            code,
            f"command failed: {argv[0]}",
            mutation_started=mutation_started,
            failure_class=(
                _classify_pointer_stderr(result.stderr)
                if code == "POINTER_RESOLUTION_FAILED" else None
            ),
        )
    return result.stdout


def _parse_manifest_digest(payload: str) -> str:
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SimpleDeployError("POINTER_INVALID", "registry manifest metadata is not JSON") from exc
    digest = value.get("digest") if type(value) is dict else None
    if type(digest) is not str or DIGEST_RE.fullmatch(digest) is None:
        _fail("POINTER_INVALID", "production pointer did not resolve to an immutable digest")
    return digest


def _parse_image_metadata(payload: str, target: TargetSpec, desired_digest: str) -> ImageMetadata:
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SimpleDeployError("IMAGE_METADATA_INVALID", "image metadata is not JSON") from exc
    if type(value) is not dict:
        _fail("IMAGE_METADATA_INVALID", "image metadata root must be an object")
    if value.get("os") != "linux" or value.get("architecture") != "arm64":
        _fail("IMAGE_METADATA_INVALID", "image platform is not linux/arm64")
    config = value.get("config")
    labels = config.get("Labels") if type(config) is dict else None
    if type(labels) is not dict:
        _fail("IMAGE_METADATA_INVALID", "image labels are missing")
    source_sha = labels.get("org.opencontainers.image.revision")
    target_alias = labels.get("io.rozkalns.simple-deploy.target")
    shared_sha = labels.get("io.rozkalns.simple-deploy.shared-revision")
    if type(source_sha) is not str or SHA1_RE.fullmatch(source_sha) is None:
        _fail("IMAGE_METADATA_INVALID", "consumer source revision label is invalid")
    if target_alias != target.target_alias:
        _fail("IMAGE_METADATA_INVALID", "image target label does not match the reviewed target")
    if shared_sha != target.shared_workflow_sha:
        _fail("IMAGE_METADATA_INVALID", "image shared-workflow revision is not allowlisted for target")
    if not DIGEST_RE.fullmatch(desired_digest):
        _fail("IMAGE_METADATA_INVALID", "desired digest is invalid")
    return ImageMetadata(desired_digest, source_sha, shared_sha)

class SimpleDeployer:
    def __init__(
        self,
        *,
        registry: TargetRegistry,
        identity: DeployerIdentity,
        state: StateStore,
        runner: CommandRunner,
        http: HttpChecker,
        compose_root: Path,
        require_root_owned_compose: bool = False,
        private_runner_factory: Any = None,
        private_admission: Any = None,
        private_rollout_enabled: bool = False,
    ):
        self.registry = registry
        self.identity = identity
        self.state = state
        self.runner = runner
        self.http = http
        self.compose_root = compose_root
        self.require_root_owned_compose = require_root_owned_compose
        self.private_runner_factory = private_runner_factory
        # Source-only injection; production construction leaves it disabled.
        self.private_admission = private_admission
        # Source-only exercise seam; production factory never enables this.
        self.private_rollout_enabled = private_rollout_enabled

    def _status_base(self, target: TargetSpec) -> dict[str, Any]:
        return {
            "timestamp": _canonical_timestamp(),
            "host_contract": HOST_CONTRACT,
            "deployer_repository": HOST_REPOSITORY,
            "deployer_source_sha": self.identity.source_sha,
            "consumer_repository": target.consumer_repository,
            "image": target.image,
        }

    def _verify_compose_file(self, target: TargetSpec) -> Path:
        path = self.compose_root / target.compose.file
        try:
            info = path.lstat()
        except FileNotFoundError as exc:
            raise SimpleDeployError("COMPOSE_CONTRACT_INVALID", "reviewed Compose file is missing") from exc
        if not stat.S_ISREG(info.st_mode) or path.is_symlink():
            _fail("COMPOSE_CONTRACT_INVALID", "reviewed Compose file must be a real regular file")
        if self.require_root_owned_compose and info.st_uid != 0:
            _fail("COMPOSE_CONTRACT_INVALID", "reviewed Compose file must be root-owned")
        if info.st_mode & 0o022:
            _fail("COMPOSE_CONTRACT_INVALID", "reviewed Compose file must not be group/world writable")
        if _sha256_file(path) != target.compose.file_sha256:
            _fail("COMPOSE_CONTRACT_INVALID", "reviewed Compose file hash drifted")
        if target.origin_counting is not None:
            expected = render_origin_compose(validate_origin_profile(target.origin_counting))
            if path.read_bytes() != expected:
                _fail("COMPOSE_CONTRACT_INVALID", "origin Compose differs from the bounded renderer")
        return path

    def _verify_private_candidate(self, target: TargetSpec) -> ReconcileResult:
        candidate = target.private_candidate
        if candidate is None or self.private_runner_factory is None:
            _fail("PRIVATE_AUTH_NOT_ACTIVATED", "private candidate requires separately installed profile")
        self._verify_compose_file(target)
        if _private_expiry(candidate.credential_expires_at) <= datetime.now(timezone.utc):
            _fail("PRIVATE_AUTH_INVALID", "reviewed credential expiry has passed")
        runner = self.private_runner_factory(target)
        ref = f"{target.image}@{candidate.digest}"
        prefix = ["docker", "buildx", "imagetools", "inspect", ref, "--format"]
        manifest = _run_required(runner, [*prefix, "{{json .Manifest}}"],
                                 timeout_seconds=POINTER_TIMEOUT_SECONDS,
                                 code="PRIVATE_CANDIDATE_INSPECT_FAILED", mutation_started=False)
        if _parse_manifest_digest(manifest) != candidate.digest:
            _fail("PRIVATE_CANDIDATE_MISMATCH", "remote digest differs from reviewed candidate")
        image = _run_required(runner, [*prefix, "{{json .Image}}"],
                              timeout_seconds=IMAGE_METADATA_TIMEOUT_SECONDS,
                              code="PRIVATE_CANDIDATE_INSPECT_FAILED", mutation_started=False)
        metadata = _parse_image_metadata(image, target, candidate.digest)
        if metadata.source_sha != candidate.source_sha:
            _fail("PRIVATE_CANDIDATE_MISMATCH", "remote source differs from reviewed candidate")
        result = "PRIVATE_CANDIDATE_VERIFIED"
        classification = {}
        kind = None
        if self.private_admission is not None:
            try:
                kind = self.private_admission(target, metadata, self.state)
            except Exception:
                kind = "MANUAL_ROLLOUT_REQUIRED"
            if kind not in ("NO_DEPLOY", "AUTO_DEPLOY_SAFE", "MANUAL_ROLLOUT_REQUIRED", "DB_HOST_APPLY_REQUIRED"):
                kind = "MANUAL_ROLLOUT_REQUIRED"
            if _private_expiry(candidate.credential_expires_at) <= datetime.now(timezone.utc):
                kind = "MANUAL_ROLLOUT_REQUIRED"
            classification = {"release_classification": kind}
            result = ("PRIVATE_RELEASE_CLASSIFIED_SOURCE_ONLY" if kind in
                      ("NO_DEPLOY", "AUTO_DEPLOY_SAFE") else "PRIVATE_RELEASE_HELD_SOURCE_ONLY")
        self.state.write_status(target.target_alias, {
            **self._status_base(target),
            **classification,
            "result": result,
            "mutation_started": False,
            "blocked": False,
            "desired_digest": candidate.digest,
            "consumer_source_sha": candidate.source_sha,
        })
        return ReconcileResult(result, target.target_alias,
                               candidate.digest, False, None, kind)

    def _resolve_pointer(self, target: TargetSpec) -> str:
        stdout = _run_required(
            self.runner,
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                f"{target.image}:{PRODUCTION_TAG}",
                "--format",
                "{{json .Manifest}}",
            ],
            timeout_seconds=POINTER_TIMEOUT_SECONDS,
            code="POINTER_RESOLUTION_FAILED",
            mutation_started=False,
        )
        return _parse_manifest_digest(stdout)

    def _inspect_image(self, target: TargetSpec, digest: str, *, origin: bool = False) -> ImageMetadata:
        stdout = _run_required(
            self.runner,
            [
                "docker",
                "buildx",
                "imagetools",
                "inspect",
                f"{ORIGIN_IMAGE if origin else target.image}@{digest}",
                "--format",
                "{{json .Image}}",
            ],
            timeout_seconds=IMAGE_METADATA_TIMEOUT_SECONDS,
            code="IMAGE_METADATA_FAILED",
            mutation_started=False,
        )
        metadata = _parse_image_metadata(stdout, target, digest)
        if target.origin_counting is not None:
            validate_origin_metadata(json.loads(stdout), target.origin_counting, target.shared_workflow_sha, derivative=origin)
        return metadata

    @staticmethod
    def _compose_prefix(target: TargetSpec, compose_file: Path, override_file: Path) -> list[str]:
        return [
            "docker",
            "compose",
            "--project-name",
            target.compose.project,
            "--file",
            str(compose_file),
            "--file",
            str(override_file),
        ]

    def _blocked_by_post_mutation_failure(self, target: TargetSpec) -> bool:
        last_status = self.state.last_status(target.target_alias)
        if last_status is None:
            return False
        return (last_status.get("mutation_started") is True and
                (last_status.get("result") == "STOP_ERROR" or
                 (target.registry_pull_profile == "private-read-only"
                  and last_status.get("result") == "MUTATION_STARTING")))

    def _write_failure(
        self,
        target: TargetSpec,
        error: SimpleDeployError,
        *,
        desired_digest: str | None,
        source_sha: str | None,
        mutation_started: bool,
    ) -> None:
        self.state.write_status(
            target.target_alias,
            {
                **self._status_base(target),
                "result": "STOP_ERROR" if mutation_started else "PRE_MUTATION_FAILURE",
                "error_code": error.code,
                "mutation_started": mutation_started,
                "blocked": mutation_started,
                "desired_digest": desired_digest,
                "consumer_source_sha": source_sha,
            },
        )

    def reconcile(self, target_alias: str) -> ReconcileResult:
        if not self.registry.execution_enabled:
            return ReconcileResult("DISABLED", None, None, False, None)

        target = self.registry.get(target_alias)
        try:
            with self.state.lock(target.target_alias):
                if self._blocked_by_post_mutation_failure(target):
                    return ReconcileResult("BLOCKED_STOP_ERROR", target.target_alias, None, False, None)
                return self._reconcile_locked(target)
        except LockBusy:
            return ReconcileResult("NO_OP_BUSY", target.target_alias, None, False, None)

    def _reconcile_locked(self, target: TargetSpec) -> ReconcileResult:
        mutation_started = False
        desired_digest: str | None = None
        source_sha: str | None = None
        try:
            private = target.registry_pull_profile == "private-read-only"
            private_runner = None
            http = self.http
            if private:
                verified = self._verify_private_candidate(target)
                if (not self.private_rollout_enabled
                        or verified.release_classification != "AUTO_DEPLOY_SAFE"):
                    return verified
                candidate = target.private_candidate
                assert candidate is not None
                desired_digest, source_sha = candidate.digest, candidate.source_sha
                image_metadata = ImageMetadata(desired_digest, source_sha, target.shared_workflow_sha)
                prior = self.state.last_success(target)
                if (prior is None or prior.get("result") != "SUCCESS"
                        or prior.get("registry_pull_profile") != "private-read-only"
                        or prior.get("deployed_digest") == desired_digest
                        or prior.get("consumer_source_sha") == source_sha
                        or target.health.unix_socket is None):
                    _fail("PRIVATE_ADMISSION_REQUIRED", "verified private baseline and socket required")
                compose_file = self._verify_compose_file(target)
                private_runner = self.private_runner_factory(target)
                http = UnixSocketHttpChecker(target.health.unix_socket)
                pointer_before = None
                profile = None
                profile_sha = None
            else:
                compose_file = self._verify_compose_file(target)
                pointer_before = self._resolve_pointer(target)
                profile = target.origin_counting
                if profile is not None and pointer_before != profile["base_digest"]:
                    self.state.write_status(target.target_alias, {
                        **self._status_base(target), "result": "HOLD_ORIGIN_PAIR_REQUIRED",
                        "error_code": "REVIEWED_DERIVATIVE_REQUIRED", "mutation_started": False,
                        "blocked": False, "desired_digest": pointer_before,
                    })
                    return ReconcileResult("HOLD_ORIGIN_PAIR_REQUIRED", target.target_alias, pointer_before, False, None)
                base_metadata_digest = profile["base_platform_digest"] if profile is not None else pointer_before
                image_metadata = self._inspect_image(target, base_metadata_digest)
                desired_digest = pointer_before
                if profile is not None:
                    desired_digest = profile["derivative_digest"]
                    image_metadata = self._inspect_image(target, desired_digest, origin=True)
                source_sha = image_metadata.source_sha
                prior = self.state.last_success(target)
                if profile is None and prior is not None and prior.get("origin_profile_sha256"):
                    _fail("ORIGIN_PROFILE_REMOVAL_FORBIDDEN", "an opted-in receipt requires an explicit reviewed recovery")
                profile_sha = origin_profile_sha256(profile) if profile is not None else None
                if (prior is not None and prior["deployed_digest"] == desired_digest
                        and (profile is None or prior.get("origin_profile_sha256") == profile_sha)):
                    self.state.write_status(
                        target.target_alias,
                        {
                            **self._status_base(target),
                            "result": "NO_OP_CURRENT",
                            "mutation_started": False,
                            "blocked": False,
                            "desired_digest": desired_digest,
                            "consumer_source_sha": source_sha,
                        },
                    )
                    return ReconcileResult("NO_OP_CURRENT", target.target_alias, desired_digest, False, False)

            image_ref = f"{ORIGIN_IMAGE if profile is not None else target.image}@{desired_digest}"
            override_file = self.state.write_override(target, image_ref)
            prefix = self._compose_prefix(target, compose_file, override_file)

            if private:
                # The candidate is immutable; refresh the trusted admission and
                # receipt immediately before the first potentially mutating call.
                if (self.state.last_success(target) != prior
                        or self.private_admission(target, image_metadata, self.state) != "AUTO_DEPLOY_SAFE"
                        or self.state.last_success(target) != prior
                        or _private_expiry(candidate.credential_expires_at) <= datetime.now(timezone.utc)):
                    _fail("PRIVATE_ADMISSION_REQUIRED", "private admission drifted")
                self._verify_compose_file(target)

            self.state.write_status(
                target.target_alias,
                {
                    **self._status_base(target),
                    "result": "MUTATION_STARTING",
                    "mutation_started": private,
                    "blocked": private,
                    "desired_digest": desired_digest,
                    "consumer_source_sha": source_sha,
                },
            )

            mutation_started = True
            pulled_id = None
            if private:
                result = private_runner.pull_private_candidate(target)
                if result.returncode != 0:
                    _fail("PRIVATE_PULL_FAILED", "fixed private pull failed", mutation_started=True)
                pulled_id = _run_required(
                    self.runner, ["docker", "image", "inspect", "--format", "{{.Id}}", image_ref],
                    timeout_seconds=30, code="CONTAINER_IDENTITY_FAILED", mutation_started=True,
                ).strip()
                if DIGEST_RE.fullmatch(pulled_id) is None:
                    _fail("CONTAINER_IDENTITY_FAILED", "private pulled image identity invalid", mutation_started=True)
            else:
                _run_required(
                    self.runner,
                    [*prefix, "pull", target.compose.service],
                    timeout_seconds=PULL_TIMEOUT_SECONDS,
                    code="COMPOSE_PULL_FAILED",
                    mutation_started=True,
                )
            _run_required(
                self.runner,
                [
                    *prefix,
                    "up",
                    "-d",
                    *(["--no-deps", "--no-build", "--pull", "never"] if private else []),
                    "--wait",
                    "--wait-timeout",
                    str(target.wait_timeout_seconds),
                    target.compose.service,
                ],
                timeout_seconds=target.wait_timeout_seconds + COMMAND_GRACE_SECONDS,
                code="COMPOSE_UP_FAILED",
                mutation_started=True,
            )

            container_id = _run_required(
                self.runner,
                [*prefix, "ps", "--quiet", target.compose.service],
                timeout_seconds=30,
                code="CONTAINER_IDENTITY_FAILED",
                mutation_started=True,
            ).strip()
            if CONTAINER_ID_RE.fullmatch(container_id) is None:
                _fail("CONTAINER_IDENTITY_FAILED", "Compose did not return one canonical container id", mutation_started=True)

            running_image = _run_required(
                self.runner,
                ["docker", "inspect", "--format", "{{.Config.Image}}", container_id],
                timeout_seconds=30,
                code="CONTAINER_IDENTITY_FAILED",
                mutation_started=True,
            ).strip()
            if running_image != image_ref:
                _fail(
                    "CONTAINER_IDENTITY_FAILED",
                    "running container is not bound to the frozen immutable image reference",
                    mutation_started=True,
                )

            if private:
                running_identity = _run_required(
                    self.runner,
                    ["docker", "inspect", "--format",
                     '{{.Image}} {{index .Config.Labels "org.opencontainers.image.revision"}}', container_id],
                    timeout_seconds=30, code="CONTAINER_IDENTITY_FAILED", mutation_started=True,
                ).strip()
                if running_identity != f"{pulled_id} {source_sha}":
                    _fail("CONTAINER_IDENTITY_FAILED", "running private image/source mismatch", mutation_started=True)

            liveness_status = http.get(target.health.liveness_url, timeout_seconds=HEALTH_TIMEOUT_SECONDS)
            if liveness_status != 200:
                _fail("LIVENESS_FAILED", "liveness endpoint did not return 200", mutation_started=True)

            readiness_status: int | None = None
            if target.health.readiness_state == "required":
                assert target.health.readiness_url is not None
                readiness_status = http.get(target.health.readiness_url, timeout_seconds=HEALTH_TIMEOUT_SECONDS)
                if readiness_status != 200:
                    _fail("READINESS_FAILED", "readiness endpoint did not return 200", mutation_started=True)

            pointer_after = None if private else self._resolve_pointer(target)
            pointer_changed = None if private else pointer_after != pointer_before

            success = {
                **self._status_base(target),
                "result": "SUCCESS",
                "deployed_digest": desired_digest,
                "image_ref": image_ref,
                "consumer_source_sha": source_sha,
                "shared_workflow_repository": SHARED_WORKFLOW_REPOSITORY,
                "shared_workflow_sha": image_metadata.shared_workflow_sha,
                "registry_pull_profile": target.registry_pull_profile,
                "compose": {
                    "project": target.compose.project,
                    "file": target.compose.file,
                    "service": target.compose.service,
                    "pull": "PASS",
                    "up_wait": "PASS",
                },
                "health": {
                    "liveness": "PASS",
                    "readiness": "PASS" if readiness_status == 200 else "NOT_APPLICABLE",
                },
                "persistent_volumes": list(target.persistent_volumes),
                "production_pointer": None if private else f"{target.image}:{PRODUCTION_TAG}",
                "pointer_digest_before": pointer_before,
                "pointer_digest_after": pointer_after,
                "pointer_changed_during_attempt": pointer_changed,
                "mutation_started": True,
            }
            if private:
                success["pulled_image_id"] = pulled_id
                success["release_classification"] = "AUTO_DEPLOY_SAFE"
            if profile is not None:
                success["origin_profile_sha256"] = profile_sha
                success["origin_base_digest"] = profile["base_digest"]
            self.state.write_success(target, success)
            self.state.write_status(
                target.target_alias,
                {
                    **success,
                    "blocked": False,
                },
            )
            return ReconcileResult("SUCCESS", target.target_alias, desired_digest, True, pointer_changed)
        except SimpleDeployError as exc:
            effective_mutation = mutation_started or exc.mutation_started
            self._write_failure(
                target,
                exc,
                desired_digest=desired_digest,
                source_sha=source_sha,
                mutation_started=effective_mutation,
            )
            raise
        except Exception:
            if target.registry_pull_profile != "private-read-only":
                raise
            error = SimpleDeployError("PRIVATE_RECONCILE_FAILED", "private reconciliation failed",
                                      mutation_started=mutation_started)
            self._write_failure(target, error, desired_digest=desired_digest,
                                source_sha=source_sha, mutation_started=mutation_started)
            raise error from None


def _safe_result_line(result: ReconcileResult) -> str:
    parts = [f"result={result.result}"]
    if result.target_alias is not None:
        parts.append(f"target={result.target_alias}")
    if result.desired_digest is not None:
        parts.append(f"digest={result.desired_digest}")
    parts.append(f"mutation_started={'true' if result.mutation_started else 'false'}")
    if result.pointer_changed_during_attempt is not None:
        parts.append(
            "pointer_changed=" + ("true" if result.pointer_changed_during_attempt else "false")
        )
    return "SIMPLE_DEPLOY " + " ".join(parts)


def _production_deployer() -> SimpleDeployer:
    _require_production_file(PRODUCTION_REGISTRY_PATH)
    _require_production_file(PRODUCTION_IDENTITY_PATH)
    registry = load_registry(PRODUCTION_REGISTRY_PATH)
    identity = load_identity(PRODUCTION_IDENTITY_PATH)
    state = StateStore(PRODUCTION_STATE_ROOT)
    docker_config = PRODUCTION_STATE_ROOT / "docker-anonymous" / "config.json"
    if docker_config.exists():
        _fail("AUTH_PROFILE_INVALID", "public anonymous profile refuses Docker credential configuration")
    return SimpleDeployer(
        registry=registry,
        identity=identity,
        state=state,
        runner=SubprocessCommandRunner(state_root=PRODUCTION_STATE_ROOT),
        http=LoopbackHttpChecker(),
        compose_root=PRODUCTION_COMPOSE_ROOT,
        require_root_owned_compose=True,
        private_runner_factory=lambda target: SubprocessCommandRunner(
            state_root=PRODUCTION_STATE_ROOT,
            private_config=_private_profile_config(PRIVATE_REGISTRY_AUTH_ROOT, target),
        ),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile static SIMPLE-DEPLOY v1 targets")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="reconcile all statically reviewed targets")
    group.add_argument("--target", help="reconcile one statically reviewed target alias")
    args = parser.parse_args(argv)

    try:
        deployer = _production_deployer()
        if not deployer.registry.execution_enabled:
            print(_safe_result_line(ReconcileResult("DISABLED", None, None, False, None)))
            return 0

        aliases = (
            [target.target_alias for target in deployer.registry.targets]
            if args.all
            else [args.target]
        )
        failed = False
        for alias in aliases:
            assert alias is not None
            try:
                result = deployer.reconcile(alias)
                print(_safe_result_line(result))
                if result.result in ("HOLD_ORIGIN_PAIR_REQUIRED", "PRIVATE_RELEASE_HELD_SOURCE_ONLY"):
                    failed = True
            except SimpleDeployError as exc:
                failed = True
                failure_suffix = (
                    f" failure_class={exc.failure_class or 'UNCLASSIFIED'}"
                    if exc.code == "POINTER_RESOLUTION_FAILED" else ""
                )
                print(
                    "SIMPLE_DEPLOY "
                    f"result=FAIL target={alias} error_code={exc.code} "
                    f"mutation_started={'true' if exc.mutation_started else 'false'}"
                    f"{failure_suffix}"
                )
        return 1 if failed else 0
    except SimpleDeployError as exc:
        failure_suffix = (
            f" failure_class={exc.failure_class or 'UNCLASSIFIED'}"
            if exc.code == "POINTER_RESOLUTION_FAILED" else ""
        )
        print(
            f"SIMPLE_DEPLOY result=FAIL error_code={exc.code} "
            f"mutation_started=false{failure_suffix}"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
