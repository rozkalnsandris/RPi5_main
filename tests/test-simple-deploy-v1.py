#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import os
import json
from pathlib import Path
import sys
import socket
import tempfile
import threading
from unittest import mock
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "ops/lib/deploy_executor/simple_deploy_v1.py"
spec = importlib.util.spec_from_file_location("simple_deploy_v1", MODULE_PATH)
assert spec and spec.loader
sd = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sd
spec.loader.exec_module(sd)

SHARED_SHA = "e05ed760791a127c7c9628696806ef39c9fe329c"
WEATHER_SHARED_SHA = "297f554519849ab8dcaadc5517e60b8269a6efaa"
SOURCE_SHA = "a" * 40
DIGEST_A = "sha256:" + "1" * 64
DIGEST_B = "sha256:" + "2" * 64
CONTAINER_ID = "3" * 64


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def target_payload(compose_hash: str) -> dict:
    return {
        "target_alias": "weather-canary",
        "consumer_repository": "rozkalnsandris/example-service",
        "image": "ghcr.io/rozkalnsandris/example-service",
        "architecture": "linux/arm64",
        "shared_workflow_sha": SHARED_SHA,
        "compose": {
            "project": "weather-canary",
            "file": "weather-canary.yml",
            "file_sha256": compose_hash,
            "service": "weather",
        },
        "health": {
            "liveness_url": "http://127.0.0.1:8080/health",
            "readiness_state": "required",
            "readiness_url": "http://127.0.0.1:8080/ready",
        },
        "wait_timeout_seconds": 60,
        "receipt_name": "weather-canary.json",
        "persistent_volumes": ["weather_data"],
        "registry_pull_profile": "public-anonymous-pull",
        "forbidden_operations": list(sd.FORBIDDEN_OPERATIONS),
    }


def registry_payload(compose_hash: str, *, enabled: bool = True) -> dict:
    return {
        "schema": sd.REGISTRY_SCHEMA,
        "schema_version": 1,
        "execution_enabled": enabled,
        "targets": [target_payload(compose_hash)],
    }


class FakeRunner:
    def __init__(self, *, pointer_after: str = DIGEST_A, failures: set[str] | None = None):
        self.pointer_calls = 0
        self.pointer_after = pointer_after
        self.failures = failures or set()
        self.calls: list[tuple[str, ...]] = []

    def run(self, argv, *, timeout_seconds):
        call = tuple(argv)
        self.calls.append(call)
        joined = " ".join(argv)
        for marker in self.failures:
            if marker in joined:
                return sd.CommandResult(1, "", "synthetic failure")

        if argv[:4] == ["docker", "buildx", "imagetools", "inspect"]:
            ref = argv[4]
            if ref.endswith(":production"):
                self.pointer_calls += 1
                digest = DIGEST_A if self.pointer_calls == 1 else self.pointer_after
                return sd.CommandResult(0, json.dumps({"digest": digest}) + "\n", "")
            if ref == f"ghcr.io/rozkalnsandris/example-service@{DIGEST_A}":
                return sd.CommandResult(
                    0,
                    json.dumps(
                        {
                            "os": "linux",
                            "architecture": "arm64",
                            "config": {
                                "Labels": {
                                    "org.opencontainers.image.revision": SOURCE_SHA,
                                    "io.rozkalns.simple-deploy.target": "weather-canary",
                                    "io.rozkalns.simple-deploy.shared-revision": SHARED_SHA,
                                }
                            },
                        }
                    )
                    + "\n",
                    "",
                )
        if argv[:2] == ["docker", "compose"] and "ps" in argv:
            return sd.CommandResult(0, CONTAINER_ID + "\n", "")
        if argv[:2] == ["docker", "inspect"]:
            return sd.CommandResult(
                0,
                f"ghcr.io/rozkalnsandris/example-service@{DIGEST_A}\n",
                "",
            )
        if argv[:2] == ["docker", "compose"]:
            return sd.CommandResult(0, "", "")
        raise AssertionError(f"unexpected command: {argv}")


class RaisingRunner(FakeRunner):
    def run(self, argv, *, timeout_seconds):
        if argv[:2] == ["docker", "compose"] and "pull" in argv:
            raise sd.SimpleDeployError("COMMAND_FAILED", "synthetic transport")
        return super().run(argv, timeout_seconds=timeout_seconds)


class FakeHttp:
    def __init__(self, statuses=None):
        self.statuses = statuses or {}
        self.calls: list[str] = []

    def get(self, url, *, timeout_seconds):
        self.calls.append(url)
        return self.statuses.get(url, 200)


class Fixture:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.compose_root = self.root / "compose"
        self.compose_root.mkdir(mode=0o700)
        self.compose = self.compose_root / "weather-canary.yml"
        self.compose.write_text("services:\n  weather:\n    image: placeholder.invalid/example\n", encoding="utf-8")
        self.compose.chmod(0o600)
        self.registry_path = self.root / "targets.json"
        self.state_root = self.root / "state"
        self.identity = sd.DeployerIdentity("b" * 40)

    def close(self):
        self.temp.cleanup()

    def write_registry(self, payload=None):
        body = registry_payload(sha256(self.compose)) if payload is None else payload
        self.registry_path.write_text(json.dumps(body), encoding="utf-8")
        return sd.load_registry(self.registry_path)

    def deployer(self, runner=None, http=None, payload=None):
        return sd.SimpleDeployer(
            registry=self.write_registry(payload),
            identity=self.identity,
            state=sd.StateStore(self.state_root),
            runner=runner or FakeRunner(),
            http=http or FakeHttp(),
            compose_root=self.compose_root,
        )


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def tearDown(self):
        self.fx.close()

    def test_repository_registry_binds_exact_reviewed_targets(self):
        registry = sd.load_registry(ROOT / "ops/deploy/simple-deploy-targets-v1.json")
        self.assertTrue(registry.execution_enabled)
        self.assertEqual(len(registry.targets), 5)

        weather = registry.get("rozkalns-weather-public-rpi5")
        self.assertEqual(weather.consumer_repository, "rozkalnsandris/rozkalns_weather")
        self.assertEqual(weather.image, "ghcr.io/rozkalnsandris/rozkalns_weather")
        self.assertEqual(weather.shared_workflow_sha, WEATHER_SHARED_SHA)
        self.assertEqual(weather.compose.project, "rozkalns-weather-public")
        self.assertEqual(weather.compose.file, "rozkalns-weather-public.yml")
        self.assertEqual(weather.compose.service, "weather")
        self.assertEqual(weather.health.liveness_url, "http://127.0.0.1:9180/health")
        self.assertEqual(weather.health.readiness_state, "required")
        self.assertEqual(weather.health.readiness_url, "http://127.0.0.1:9180/ready")
        self.assertEqual(weather.wait_timeout_seconds, 180)
        self.assertEqual(weather.persistent_volumes, ("weather_data",))
        self.assertEqual(weather.registry_pull_profile, "public-anonymous-pull")
        self.assertEqual(weather.forbidden_operations, sd.FORBIDDEN_OPERATIONS)

        weather_compose = ROOT / "ops/deploy/simple-deploy-compose" / weather.compose.file
        self.assertTrue(weather_compose.is_file())
        self.assertEqual(sha256(weather_compose), weather.compose.file_sha256)
        self.assertEqual(
            weather.compose.file_sha256,
            "eddbe28efd5270c350adcf18413839ed80d27d95387473cf7f4e2bf68584a04c",
        )

        private_home_baseline = sd.load_registry(
            ROOT / "ops/deploy/baselines/simple-deploy-targets-weather-private-home-v1.json"
        )
        self.assertEqual(
            private_home_baseline.get("rozkalns-weather-public-rpi5").compose.file_sha256,
            weather.compose.file_sha256,
        )

        hermes = registry.get("hermes-deals")
        self.assertEqual(hermes.consumer_repository, "rozkalnsandris/hermes-deals")
        self.assertEqual(hermes.image, "ghcr.io/rozkalnsandris/hermes-deals")
        self.assertEqual(hermes.shared_workflow_sha, SHARED_SHA)
        self.assertEqual(hermes.compose.project, "hermes-deals")
        self.assertEqual(hermes.compose.file, "hermes-deals-household-api.yml")
        self.assertEqual(hermes.compose.service, "api")
        self.assertEqual(hermes.health.liveness_url, "http://127.0.0.1:9128/api/health")
        self.assertEqual(hermes.health.readiness_state, "not-applicable")
        self.assertIsNone(hermes.health.readiness_url)
        self.assertEqual(hermes.wait_timeout_seconds, 180)
        self.assertEqual(hermes.persistent_volumes, ("hermes_deals_pgdata",))
        self.assertEqual(hermes.registry_pull_profile, "public-anonymous-pull")
        self.assertEqual(hermes.forbidden_operations, sd.FORBIDDEN_OPERATIONS)

        hermes_compose = ROOT / "ops/deploy/simple-deploy-compose" / hermes.compose.file
        self.assertTrue(hermes_compose.is_file())
        self.assertEqual(sha256(hermes_compose), hermes.compose.file_sha256)
        self.assertEqual(
            hermes.compose.file_sha256,
            "bc78b165b479b1dfcd7bcd12df28d09b649ca68f56d6bfdfa61be280f6e1dad3",
        )

    def test_valid_static_target_parses(self):
        registry = self.fx.write_registry()
        target = registry.get("weather-canary")
        self.assertEqual(target.image, "ghcr.io/rozkalnsandris/example-service")
        self.assertEqual(target.shared_workflow_sha, SHARED_SHA)
        self.assertEqual(target.forbidden_operations, sd.FORBIDDEN_OPERATIONS)

    def test_unknown_authority_fields_are_rejected(self):
        for field, value in (
            ("command", ["sh", "-c", "id"]),
            ("path", "/tmp/arbitrary"),
            ("secret", "not-a-real-secret"),
            ("environment", {"X": "Y"}),
        ):
            with self.subTest(field=field):
                payload = registry_payload(sha256(self.fx.compose))
                payload["targets"][0][field] = value
                self.fx.registry_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaisesRegex(sd.SimpleDeployError, "REGISTRY_SCHEMA"):
                    sd.load_registry(self.fx.registry_path)

    def test_compose_file_cannot_be_path_authority(self):
        for value in ("../compose.yml", "/etc/compose.yml", "nested/compose.yml", "compose"):
            with self.subTest(value=value):
                payload = registry_payload(sha256(self.fx.compose))
                payload["targets"][0]["compose"]["file"] = value
                self.fx.registry_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(sd.SimpleDeployError):
                    sd.load_registry(self.fx.registry_path)

    def test_health_endpoint_must_be_fixed_loopback(self):
        for value in (
            "https://127.0.0.1:8080/health",
            "http://localhost:8080/health",
            "http://127.0.0.1/health",
            "http://user:pw@127.0.0.1:8080/health",
            "http://127.0.0.1:8080/health?token=x",
        ):
            with self.subTest(value=value):
                payload = registry_payload(sha256(self.fx.compose))
                payload["targets"][0]["health"]["liveness_url"] = value
                self.fx.registry_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(sd.SimpleDeployError):
                    sd.load_registry(self.fx.registry_path)

    def test_image_architecture_and_exclusions_are_fixed(self):
        cases = (
            ("image", "ghcr.io/other/example-service"),
            ("architecture", "linux/amd64"),
            ("forbidden_operations", list(sd.FORBIDDEN_OPERATIONS[:-1])),
        )
        for field, value in cases:
            with self.subTest(field=field):
                payload = registry_payload(sha256(self.fx.compose))
                payload["targets"][0][field] = value
                self.fx.registry_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(sd.SimpleDeployError):
                    sd.load_registry(self.fx.registry_path)


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def tearDown(self):
        self.fx.close()

    def test_new_digest_deploys_exact_digest_and_records_success(self):
        runner = FakeRunner()
        http = FakeHttp()
        deployer = self.fx.deployer(runner=runner, http=http)
        result = deployer.reconcile("weather-canary")
        self.assertEqual(result.result, "SUCCESS")
        self.assertEqual(result.desired_digest, DIGEST_A)
        self.assertTrue(result.mutation_started)
        self.assertFalse(result.pointer_changed_during_attempt)

        calls = [" ".join(call) for call in runner.calls]
        self.assertTrue(any(" compose " in f" {call} " and " pull weather" in call for call in calls))
        self.assertTrue(any(" up -d --wait --wait-timeout 60 weather" in call for call in calls))
        self.assertFalse(any(" down" in call or "volume rm" in call or "sudo" in call for call in calls))

        override = self.fx.state_root / "overrides/weather-canary.yaml"
        self.assertIn(
            f"ghcr.io/rozkalnsandris/example-service@{DIGEST_A}",
            override.read_text(encoding="utf-8"),
        )
        receipt = json.loads((self.fx.state_root / "receipts/weather-canary.json").read_text())
        self.assertEqual(receipt["deployed_digest"], DIGEST_A)
        self.assertEqual(receipt["consumer_source_sha"], SOURCE_SHA)
        self.assertEqual(receipt["shared_workflow_sha"], SHARED_SHA)
        self.assertEqual(receipt["health"]["readiness"], "PASS")
        self.assertEqual(http.calls, [
            "http://127.0.0.1:8080/health",
            "http://127.0.0.1:8080/ready",
        ])

    def test_same_successful_digest_is_no_op(self):
        first = FakeRunner()
        deployer = self.fx.deployer(runner=first)
        self.assertEqual(deployer.reconcile("weather-canary").result, "SUCCESS")

        second = FakeRunner()
        deployer2 = self.fx.deployer(runner=second)
        result = deployer2.reconcile("weather-canary")
        self.assertEqual(result.result, "NO_OP_CURRENT")
        self.assertFalse(result.mutation_started)
        self.assertFalse(any(call[:2] == ("docker", "compose") for call in second.calls))

    def test_pointer_change_during_attempt_waits_for_next_reconciliation(self):
        runner = FakeRunner(pointer_after=DIGEST_B)
        result = self.fx.deployer(runner=runner).reconcile("weather-canary")
        self.assertEqual(result.result, "SUCCESS")
        self.assertEqual(result.desired_digest, DIGEST_A)
        self.assertTrue(result.pointer_changed_during_attempt)
        receipt = json.loads((self.fx.state_root / "receipts/weather-canary.json").read_text())
        self.assertEqual(receipt["pointer_digest_before"], DIGEST_A)
        self.assertEqual(receipt["pointer_digest_after"], DIGEST_B)
        self.assertTrue(receipt["pointer_changed_during_attempt"])
        self.assertEqual(receipt["deployed_digest"], DIGEST_A)

    def test_readiness_not_applicable_is_explicit(self):
        payload = registry_payload(sha256(self.fx.compose))
        payload["targets"][0]["health"]["readiness_state"] = "not-applicable"
        payload["targets"][0]["health"]["readiness_url"] = None
        http = FakeHttp()
        result = self.fx.deployer(http=http, payload=payload).reconcile("weather-canary")
        self.assertEqual(result.result, "SUCCESS")
        self.assertEqual(http.calls, ["http://127.0.0.1:8080/health"])
        receipt = json.loads((self.fx.state_root / "receipts/weather-canary.json").read_text())
        self.assertEqual(receipt["health"]["readiness"], "NOT_APPLICABLE")

    def test_private_pull_profile_is_separate_and_pre_mutation(self):
        payload = registry_payload(sha256(self.fx.compose))
        payload["targets"][0]["registry_pull_profile"] = "private-read-only"
        runner = FakeRunner()
        with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_AUTH_NOT_ACTIVATED") as caught:
            self.fx.deployer(runner=runner, payload=payload).reconcile("weather-canary")
        self.assertFalse(caught.exception.mutation_started)
        self.assertEqual(runner.calls, [])
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "PRE_MUTATION_FAILURE")
        self.assertFalse(status["blocked"])

    def private_payload(self):
        payload = registry_payload(sha256(self.fx.compose))
        target = payload["targets"][0]
        target["registry_pull_profile"] = "private-read-only"
        target["private_candidate"] = {
            "digest": DIGEST_A, "source_sha": SOURCE_SHA,
            "credential_expires_at": "2099-01-01T00:00:00Z",
        }
        return payload

    def test_private_candidate_only_remote_metadata_never_compose(self):
        class PrivateRunner(FakeRunner):
            def run(self, argv, *, timeout_seconds):
                if argv[-1] == "{{json .Manifest}}":
                    self.calls.append(tuple(argv))
                    return sd.CommandResult(0, json.dumps({"digest": DIGEST_A}), "")
                return super().run(argv, timeout_seconds=timeout_seconds)
        private = PrivateRunner()
        public = FakeRunner()
        deployer = self.fx.deployer(runner=public, payload=self.private_payload())
        deployer.private_runner_factory = lambda target: private
        result = deployer.reconcile("weather-canary")
        self.assertEqual(result.result, "PRIVATE_CANDIDATE_VERIFIED")
        self.assertFalse(result.mutation_started)
        self.assertEqual(public.calls, [])
        self.assertEqual(len(private.calls), 2)
        self.assertTrue(all(call[4].endswith("@" + DIGEST_A) for call in private.calls))
        self.assertFalse((self.fx.state_root / "receipts/weather-canary.json").exists())
        self.assertFalse((self.fx.state_root / "overrides/weather-canary.yml").exists())


    def test_private_admission_under_existing_lock_and_no_deploy(self):
        class PrivateRunner(FakeRunner):
            def run(self, argv, *, timeout_seconds):
                if argv[-1] == "{{json .Manifest}}":
                    self.calls.append(tuple(argv))
                    return sd.CommandResult(0, json.dumps({"digest": DIGEST_A}), "")
                return super().run(argv, timeout_seconds=timeout_seconds)
        private = PrivateRunner()
        public = FakeRunner()
        deployer = self.fx.deployer(runner=public, payload=self.private_payload())
        deployer.private_runner_factory = lambda target: private

        def admission(target, metadata, state):
            with self.assertRaises(sd.LockBusy):
                with state.lock(target.target_alias):
                    self.fail("admission ran outside the existing lock")
            self.assertEqual(metadata.digest, DIGEST_A)
            return "AUTO_DEPLOY_SAFE"

        deployer.private_admission = mock.Mock(side_effect=admission)
        result = deployer.reconcile("weather-canary")
        self.assertEqual(result.result, "PRIVATE_RELEASE_CLASSIFIED_SOURCE_ONLY")
        self.assertFalse(result.mutation_started)
        self.assertEqual(public.calls, [])
        self.assertEqual(len(private.calls), 2)
        self.assertIsNone(deployer.state.last_success(deployer.registry.get("weather-canary")))
        self.assertEqual(deployer.state.last_status("weather-canary")["release_classification"], "AUTO_DEPLOY_SAFE")
        deployer.state.write_status("weather-canary", {"result": "STOP_ERROR", "mutation_started": True})
        self.assertEqual(deployer.reconcile("weather-canary").result, "BLOCKED_STOP_ERROR")
        self.assertEqual(deployer.private_admission.call_count, 1)
        self.assertEqual(len(private.calls), 2)

    def test_private_admission_unknown_class_is_held(self):
        private = mock.Mock()
        image = {"os": "linux", "architecture": "arm64", "config": {"Labels": {
            "org.opencontainers.image.revision": SOURCE_SHA,
            "io.rozkalns.simple-deploy.target": "weather-canary",
            "io.rozkalns.simple-deploy.shared-revision": SHARED_SHA}}}
        private.run.side_effect = [sd.CommandResult(0, json.dumps({"digest": DIGEST_A}), ""),
                                   sd.CommandResult(0, json.dumps(image), "")]
        deployer = self.fx.deployer(payload=self.private_payload())
        deployer.private_runner_factory = lambda target: private
        deployer.private_admission = lambda *args: "UNKNOWN"
        self.assertEqual(deployer.reconcile("weather-canary").result, "PRIVATE_RELEASE_HELD_SOURCE_ONLY")
        self.assertEqual(deployer.state.last_status("weather-canary")["release_classification"], "MANUAL_ROLLOUT_REQUIRED")
        self.assertEqual(len(deployer.runner.calls), 0)


    def private_rollout_fixture(self, *, kind="AUTO_DEPLOY_SAFE", receipt=True, pull_code=0, running_ok=True):
        payload = self.private_payload()
        health = payload["targets"][0]["health"]
        health.update(unix_socket="/var/lib/example-service/origin/service.sock",
                      liveness_url="http://localhost/health", readiness_url="http://localhost/ready")
        class PrivateRunner(FakeRunner):
            def run(self, argv, *, timeout_seconds):
                if argv[-1] == "{{json .Manifest}}":
                    self.calls.append(tuple(argv))
                    return sd.CommandResult(0, json.dumps({"digest": DIGEST_A}), "")
                return super().run(argv, timeout_seconds=timeout_seconds)
            def pull_private_candidate(self, target):
                self.calls.append(("fixed-private-pull", target.image, target.private_candidate.digest))
                return sd.CommandResult(pull_code, "", "synthetic")
        class LocalRunner(FakeRunner):
            def run(self, argv, *, timeout_seconds):
                if argv[:3] == ["docker", "image", "inspect"]:
                    self.calls.append(tuple(argv))
                    return sd.CommandResult(0, DIGEST_B, "")
                if argv[:2] == ["docker", "inspect"] and argv[3].startswith("{{.Image}}"):
                    self.calls.append(tuple(argv))
                    return sd.CommandResult(0, DIGEST_B + " " + (SOURCE_SHA if running_ok else "0"*40), "")
                return super().run(argv, timeout_seconds=timeout_seconds)
        private, local = PrivateRunner(), LocalRunner()
        deployer = self.fx.deployer(runner=local, payload=payload)
        deployer.private_runner_factory = lambda target: private
        deployer.private_rollout_enabled = True
        deployer.private_admission = mock.Mock(return_value=kind)
        target = deployer.registry.get("weather-canary")
        if receipt:
            deployer.state.write_success(target, {"image": target.image, "result": "SUCCESS",
                "registry_pull_profile": "private-read-only", "deployed_digest": DIGEST_B,
                "consumer_source_sha": "b"*40})
        return deployer, target, private, local

    def test_private_rollout_uses_fixed_existing_compose_and_socket(self):
        deployer, target, private, local = self.private_rollout_fixture()
        health = FakeHttp()
        with mock.patch.object(sd, "UnixSocketHttpChecker", return_value=health) as checker:
            result = deployer.reconcile(target.target_alias)
        self.assertEqual(result.result, "SUCCESS")
        self.assertEqual(private.calls[-1], ("fixed-private-pull", target.image, DIGEST_A))
        checker.assert_called_once_with(target.health.unix_socket)
        self.assertEqual(health.calls, [target.health.liveness_url, target.health.readiness_url])
        self.assertEqual(deployer.http.calls, [])
        self.assertEqual(deployer.private_admission.call_count, 2)
        self.assertEqual(local.pointer_calls, 0)
        self.assertTrue(any(" up -d --no-deps --no-build --pull never --wait --wait-timeout 60 weather" in " ".join(call) for call in local.calls))
        self.assertFalse(any(" pull weather" in " ".join(call) for call in local.calls))
        receipt = deployer.state.last_success(target)
        self.assertEqual(receipt["deployed_digest"], DIGEST_A)
        self.assertEqual(receipt["consumer_source_sha"], SOURCE_SHA)
        self.assertEqual(receipt["pulled_image_id"], DIGEST_B)
        self.assertIsNone(receipt["production_pointer"])
        self.assertEqual(receipt["health"], {"liveness": "PASS", "readiness": "PASS"})

    def test_private_rollout_denied_classification_never_pulls(self):
        for kind in ("NO_DEPLOY", "MANUAL_ROLLOUT_REQUIRED", "DB_HOST_APPLY_REQUIRED", "UNKNOWN"):
            with self.subTest(kind=kind):
                deployer, target, private, local = self.private_rollout_fixture(kind=kind)
                result = deployer.reconcile(target.target_alias)
                self.assertFalse(result.mutation_started)
                self.assertEqual(len(private.calls), 2)
                self.assertEqual(local.calls, [])

    def test_private_rollout_missing_baseline_never_pulls(self):
        deployer, target, private, local = self.private_rollout_fixture(receipt=False)
        with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_ADMISSION_REQUIRED"):
            deployer.reconcile(target.target_alias)
        self.assertEqual(len(private.calls), 2)
        self.assertEqual(local.calls, [])

    def test_private_rollout_revalidation_failure_never_pulls(self):
        deployer, target, private, local = self.private_rollout_fixture()
        deployer.private_admission.side_effect = ["AUTO_DEPLOY_SAFE", "MANUAL_ROLLOUT_REQUIRED"]
        with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_ADMISSION_REQUIRED"):
            deployer.reconcile(target.target_alias)
        self.assertEqual(len(private.calls), 2)
        self.assertEqual(local.calls, [])

    def test_private_pull_failure_latches_stop_without_fallback(self):
        deployer, target, private, local = self.private_rollout_fixture(pull_code=1)
        with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_PULL_FAILED"):
            deployer.reconcile(target.target_alias)
        self.assertEqual(deployer.state.last_success(target)["deployed_digest"], DIGEST_B)
        self.assertEqual(deployer.reconcile(target.target_alias).result, "BLOCKED_STOP_ERROR")
        self.assertEqual(len(private.calls), 3)
        self.assertEqual(local.calls, [])

    def test_private_interrupted_pull_latch_blocks_next_attempt(self):
        deployer, target, private, local = self.private_rollout_fixture()
        deployer.state.write_status(target.target_alias, {"result": "MUTATION_STARTING", "mutation_started": True})
        self.assertEqual(deployer.reconcile(target.target_alias).result, "BLOCKED_STOP_ERROR")
        self.assertEqual(private.calls, [])
        self.assertEqual(local.calls, [])

    def test_private_health_or_identity_failure_preserves_prior_receipt(self):
        for running_ok, status, error in ((False, 200, "CONTAINER_IDENTITY_FAILED"), (True, 503, "READINESS_FAILED")):
            with self.subTest(error=error):
                # Each attempted mutation has a fresh synthetic state root.
                deployer, target, private, local = self.private_rollout_fixture(running_ok=running_ok)
                if deployer.state.last_status(target.target_alias) is not None:
                    deployer.state = sd.StateStore(self.fx.root / "second-state")
                    deployer.state.write_success(target, {"image": target.image, "result": "SUCCESS",
                        "registry_pull_profile": "private-read-only", "deployed_digest": DIGEST_B,
                        "consumer_source_sha": "b"*40})
                with mock.patch.object(sd, "UnixSocketHttpChecker", return_value=FakeHttp({target.health.readiness_url: status})):
                    with self.assertRaisesRegex(sd.SimpleDeployError, error):
                        deployer.reconcile(target.target_alias)
                self.assertEqual(deployer.state.last_success(target)["deployed_digest"], DIGEST_B)
                self.assertEqual(deployer.reconcile(target.target_alias).result, "BLOCKED_STOP_ERROR")

    def test_private_pull_runner_only_fixed_digest_with_isolated_config(self):
        target = self.fx.write_registry(self.private_payload()).get("weather-canary")
        config = self.fx.root / "synthetic-config"
        runner = sd.SubprocessCommandRunner(state_root=self.fx.root, private_config=config)
        with mock.patch.object(sd, "_private_profile_config", return_value=config), mock.patch.object(runner, "_execute", return_value=sd.CommandResult(0, "", "")) as execute:
            runner.pull_private_candidate(target)
            args, timeout, env = execute.call_args.args
            self.assertEqual(args, ["docker", "pull", "--platform", "linux/arm64", target.image+"@"+DIGEST_A])
            self.assertEqual(timeout, sd.PULL_TIMEOUT_SECONDS)
            self.assertEqual(env["DOCKER_CONFIG"], str(config))
            self.assertNotEqual(env["HOME"], str(self.fx.root))
        with mock.patch.object(sd, "_private_profile_config", return_value=config/"wrong"), mock.patch.object(runner, "_execute") as execute:
            with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_AUTH_INVALID"):
                runner.pull_private_candidate(target)
            execute.assert_not_called()

    def test_private_denied_and_wrong_digest_never_fallback(self):
        for result in (sd.CommandResult(1, "", "synthetic denial"),
                       sd.CommandResult(0, json.dumps({"digest": DIGEST_B}), "")):
            with self.subTest(result=result.returncode):
                private = mock.Mock()
                private.run.return_value = result
                public = FakeRunner()
                deployer = self.fx.deployer(runner=public, payload=self.private_payload())
                deployer.private_runner_factory = lambda target: private
                with self.assertRaises(sd.SimpleDeployError) as caught:
                    deployer.reconcile("weather-canary")
                self.assertFalse(caught.exception.mutation_started)
                self.assertEqual(private.run.call_count, 1)
                self.assertEqual(public.calls, [])

    def test_private_expired_profile_stops_before_factory(self):
        payload = self.private_payload()
        payload["targets"][0]["private_candidate"]["credential_expires_at"] = "2000-01-01T00:00:00Z"
        deployer = self.fx.deployer(payload=payload)
        factory = mock.Mock()
        deployer.private_runner_factory = factory
        with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_AUTH_INVALID"):
            deployer.reconcile("weather-canary")
        factory.assert_not_called()

    def test_private_config_is_target_bound_and_rejects_helpers(self):
        target = self.fx.write_registry(self.private_payload()).get("weather-canary")
        root = self.fx.root / "registry-auth"
        root.mkdir(mode=0o750)
        root.chmod(0o750)
        directory = root / target.target_alias
        directory.mkdir(mode=0o750)
        directory.chmod(0o750)
        config = directory / "config.json"
        config.write_text(json.dumps({"auths": {"ghcr.io": {"auth": "SYNTHETIC_ONLY"}}}))
        config.chmod(0o640)
        self.assertEqual(sd._private_profile_config(root, target, uid=os.geteuid(), gid=os.getegid()), directory)
        for data in ({"auths": {}}, {"auths": {"ghcr.io": {"auth": "SYNTHETIC_ONLY"}}, "credsStore": "other"},
                     {"auths": {"other.invalid": {"auth": "SYNTHETIC_ONLY"}}}):
            config.write_text(json.dumps(data))
            with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_AUTH_INVALID"):
                sd._private_profile_config(root, target, uid=os.geteuid(), gid=os.getegid())
        config.chmod(0o644)
        with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_AUTH_INVALID"):
            sd._private_profile_config(root, target, uid=os.geteuid(), gid=os.getegid())

    def test_private_runner_cannot_pull_or_run_container(self):
        runner = sd.SubprocessCommandRunner(state_root=self.fx.root, private_config=self.fx.root / "not-read")
        with mock.patch.object(sd.subprocess, "run") as process:
            with self.assertRaisesRegex(sd.SimpleDeployError, "PRIVATE_COMMAND_INVALID"):
                runner.run(["docker", "pull", "example"], timeout_seconds=10)
            process.assert_not_called()

    def test_unix_health_requires_private_and_fixed_path(self):
        payload = self.private_payload()
        health = payload["targets"][0]["health"]
        health.update(unix_socket="/var/lib/example-service/origin/service.sock",
                      liveness_url="http://localhost/health", readiness_url="http://localhost/ready")
        target = self.fx.write_registry(payload).get("weather-canary")
        self.assertEqual(target.health.unix_socket, health["unix_socket"])
        health["liveness_url"] = "http://example.invalid/health"
        with self.assertRaises(sd.SimpleDeployError):
            self.fx.write_registry(payload)
        health["liveness_url"] = "http://localhost/health"
        health["unix_socket"] = "/var/lib/../example/service.sock"
        with self.assertRaises(sd.SimpleDeployError):
            self.fx.write_registry(payload)

    def test_unix_health_uses_actual_synthetic_socket_and_no_redirect(self):
        path = str(self.fx.root / "health.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(path)
            server.listen(1)
            server.settimeout(3)
            received = []
            def reply():
                peer, _ = server.accept()
                with peer:
                    peer.settimeout(3)
                    received.append(peer.recv(4096))
                    peer.sendall(b"HTTP/1.1 302 Found\r\nLocation: http://example.invalid/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            worker = threading.Thread(target=reply, daemon=True)
            worker.start()
            self.assertEqual(sd.UnixSocketHttpChecker(path).get("http://localhost/health", timeout_seconds=3), 302)
            worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertTrue(received[0].startswith(b"GET /health HTTP/1.1"))

    def test_compose_hash_drift_fails_before_mutation(self):
        deployer = self.fx.deployer()
        self.fx.compose.write_text("drift\n", encoding="utf-8")
        with self.assertRaisesRegex(sd.SimpleDeployError, "COMPOSE_CONTRACT_INVALID") as caught:
            deployer.reconcile("weather-canary")
        self.assertFalse(caught.exception.mutation_started)
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "PRE_MUTATION_FAILURE")
        self.assertFalse(status["blocked"])

    def test_pull_failure_blocks_future_automatic_attempts(self):
        runner = FakeRunner(failures={" pull weather"})
        deployer = self.fx.deployer(runner=runner)
        with self.assertRaisesRegex(sd.SimpleDeployError, "COMPOSE_PULL_FAILED") as caught:
            deployer.reconcile("weather-canary")
        self.assertTrue(caught.exception.mutation_started)
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "STOP_ERROR")
        self.assertTrue(status["blocked"])
        count = len(runner.calls)
        result = deployer.reconcile("weather-canary")
        self.assertEqual(result.result, "BLOCKED_STOP_ERROR")
        self.assertEqual(len(runner.calls), count)

    def test_runner_transport_failure_is_post_mutation(self):
        runner = RaisingRunner()
        with self.assertRaisesRegex(sd.SimpleDeployError, "COMPOSE_PULL_FAILED") as caught:
            self.fx.deployer(runner=runner).reconcile("weather-canary")
        self.assertTrue(caught.exception.mutation_started)
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "STOP_ERROR")
        self.assertTrue(status["mutation_started"])

    def test_liveness_failure_blocks_target(self):
        http = FakeHttp({"http://127.0.0.1:8080/health": 503})
        with self.assertRaisesRegex(sd.SimpleDeployError, "LIVENESS_FAILED") as caught:
            self.fx.deployer(http=http).reconcile("weather-canary")
        self.assertTrue(caught.exception.mutation_started)
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "STOP_ERROR")

    def test_readiness_failure_blocks_target(self):
        http = FakeHttp({"http://127.0.0.1:8080/ready": 503})
        with self.assertRaisesRegex(sd.SimpleDeployError, "READINESS_FAILED") as caught:
            self.fx.deployer(http=http).reconcile("weather-canary")
        self.assertTrue(caught.exception.mutation_started)
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "STOP_ERROR")
        self.assertTrue(status["blocked"])

    def test_compose_up_timeout_like_transport_failure_blocks_target(self):
        class TimeoutRunner(FakeRunner):
            def run(self, argv, *, timeout_seconds):
                if argv[:2] == ["docker", "compose"] and "up" in argv:
                    raise sd.SimpleDeployError("COMMAND_FAILED", "synthetic timeout")
                return super().run(argv, timeout_seconds=timeout_seconds)

        with self.assertRaisesRegex(sd.SimpleDeployError, "COMPOSE_UP_FAILED") as caught:
            self.fx.deployer(runner=TimeoutRunner()).reconcile("weather-canary")
        self.assertTrue(caught.exception.mutation_started)
        status = json.loads((self.fx.state_root / "status/weather-canary.json").read_text())
        self.assertEqual(status["result"], "STOP_ERROR")
        self.assertTrue(status["blocked"])

    def test_running_container_must_use_frozen_digest(self):
        class WrongImageRunner(FakeRunner):
            def run(self, argv, *, timeout_seconds):
                if argv[:2] == ["docker", "inspect"]:
                    self.calls.append(tuple(argv))
                    return sd.CommandResult(0, "ghcr.io/rozkalnsandris/example-service:production\n", "")
                return super().run(argv, timeout_seconds=timeout_seconds)

        with self.assertRaisesRegex(sd.SimpleDeployError, "CONTAINER_IDENTITY_FAILED") as caught:
            self.fx.deployer(runner=WrongImageRunner()).reconcile("weather-canary")
        self.assertTrue(caught.exception.mutation_started)

    def test_disabled_registry_never_resolves_target_or_runs_commands(self):
        payload = registry_payload(sha256(self.fx.compose), enabled=False)
        runner = FakeRunner()
        result = self.fx.deployer(runner=runner, payload=payload).reconcile("arbitrary-not-allowlisted")
        self.assertEqual(result.result, "DISABLED")
        self.assertEqual(runner.calls, [])


class ContractTests(unittest.TestCase):
    def test_machine_contract_tracks_reviewed_targets_and_pins_shared_revision(self):
        contract = json.loads((ROOT / "ops/contracts/simple-deploy-host-v1.json").read_text())
        self.assertEqual(contract["issue"], 666)
        self.assertEqual(
            contract["status"],
            "WEATHER_ACTIVE_HERMES_DEALS_TECH_CV_AND_COLORING_PAGES_SOURCE_TARGETS_REGISTERED_LIVE_CUTOVERS_REQUIRED",
        )
        self.assertEqual(contract["shared_contract"]["revision"], SHARED_SHA)
        self.assertTrue(contract["registry"]["execution_enabled_in_source"])
        self.assertEqual(contract["registry"]["initial_targets"], 1)
        self.assertEqual(contract["registry"]["current_reviewed_targets"], 5)
        self.assertTrue(contract["registry"]["target_adoption_requires_tracked_source_change"])
        reviewed = contract["registry"]["reviewed_targets"]
        self.assertEqual(len(reviewed), 5)
        self.assertEqual(reviewed[0]["target_alias"], "rozkalns-weather-public-rpi5")
        self.assertEqual(
            reviewed[0]["consumer_contract_revision"],
            "f658041dfcd6f84994594ddac776b3cf9702e174",
        )
        self.assertEqual(reviewed[0]["shared_workflow_sha"], WEATHER_SHARED_SHA)
        self.assertEqual(reviewed[0]["wait_timeout_seconds"], 180)
        self.assertEqual(
            reviewed[0]["private_runtime_config_path"],
            "/etc/rozkalns-simple-deployer/private/rozkalns-weather-private-home.env",
        )
        self.assertEqual(reviewed[0]["operational_runtime_mode"], "private-home")
        self.assertEqual(reviewed[1]["target_alias"], "hermes-deals")
        self.assertEqual(
            reviewed[1]["consumer_contract_revision"],
            "4467939c8c26378ee6d8dc3029fba2e562c5e48c",
        )
        self.assertEqual(reviewed[1]["compatibility_prerequisite_issue"], 690)
        self.assertEqual(reviewed[1]["source_registration_issue"], 692)
        self.assertEqual(
            reviewed[1]["compose_sha256"],
            "bc78b165b479b1dfcd7bcd12df28d09b649ca68f56d6bfdfa61be280f6e1dad3",
        )
        self.assertEqual(reviewed[1]["liveness_url"], "http://127.0.0.1:9128/api/health")
        self.assertEqual(reviewed[1]["readiness_state"], "not-applicable")
        self.assertEqual(reviewed[1]["wait_timeout_seconds"], 180)
        self.assertEqual(reviewed[1]["registry_pull_profile"], "public-anonymous-pull")
        self.assertEqual(reviewed[2]["target_alias"], "hermes-tech-public-rpi5")
        self.assertEqual(reviewed[3]["target_alias"], "rozkalns-cv-rpi5")
        self.assertEqual(
            reviewed[3]["consumer_contract_revision"],
            "139fb7046c77e1e58ec4a0876db3dddb96c85cb5",
        )
        self.assertEqual(reviewed[3]["compatibility_prerequisite_pr"], 741)
        self.assertEqual(
            reviewed[3]["compose_sha256"],
            "6f14d9cbe07b2c03c4e9e14172de4318c1e8d591b97dd595dd82aacb38b7f19c",
        )
        self.assertEqual(reviewed[3]["persistent_data_home_resolution"], "passwd_database")
        self.assertEqual(reviewed[3]["persistent_data_relative_path"], "docker/cv/bot/data")
        self.assertEqual(reviewed[3]["compose_interpolation_env_path"], "/etc/rozkalns-simple-deployer/compose/.env")
        self.assertEqual(
            reviewed[3]["compose_interpolation_variables"],
            {"persistent_data": "ROZKALNS_CV_DATA_PATH"},
        )
        self.assertFalse(reviewed[3]["persistent_data_create_host_path"])
        self.assertEqual(
            reviewed[3]["private_runtime_config_path"],
            "/etc/rozkalns-simple-deployer/private/rozkalns-cv.env",
        )
        self.assertEqual(
            reviewed[3]["private_runtime_config_materializer"],
            "scripts/materialize-simple-deploy-rozkalns-cv-private-env-v1.py",
        )
        self.assertTrue(reviewed[3]["materializes_private_runtime_config_boundary"])
        self.assertTrue(reviewed[3]["reuses_existing_persistent_data"])
        self.assertEqual(reviewed[3]["liveness_url"], "http://127.0.0.1:8088/api/health")
        self.assertEqual(reviewed[3]["readiness_state"], "required")
        self.assertEqual(
            reviewed[3]["readiness_url"],
            "http://127.0.0.1:8088/api/health/ready",
        )
        self.assertEqual(reviewed[3]["wait_timeout_seconds"], 180)
        self.assertEqual(reviewed[3]["registry_pull_profile"], "public-anonymous-pull")
        self.assertEqual(reviewed[4]["target_alias"], "coloring-pages-public-rpi5")
        self.assertEqual(
            reviewed[4]["consumer_contract_revision"],
            "eaeed0c8f3d973dc938892abdd69d12437ac049e",
        )
        self.assertEqual(reviewed[4]["source_registration_issue"], 838)
        self.assertEqual(reviewed[4]["media_store_update_issue"], 855)
        self.assertEqual(reviewed[4]["persistent_content_identity"], "coloring_pages_content")
        self.assertEqual(
            reviewed[4]["persistent_content_host_path"],
            "/srv/coloring-pages-content/public",
        )
        self.assertEqual(
            reviewed[4]["persistent_content_container_path"],
            "/var/lib/coloring-pages/public",
        )
        self.assertTrue(reviewed[4]["persistent_content_read_only"])
        self.assertFalse(reviewed[4]["persistent_content_create_host_path"])
        self.assertEqual(
            reviewed[4]["compose_sha256"],
            "142c30bdd1080de90360f287e5b6fae27611c535caef0a41a09a998528bcbbc2",
        )
        self.assertEqual(reviewed[4]["liveness_url"], "http://127.0.0.1:9191/health")
        self.assertEqual(reviewed[4]["readiness_state"], "required")
        self.assertEqual(reviewed[4]["readiness_url"], "http://127.0.0.1:9191/ready")
        self.assertEqual(reviewed[4]["wait_timeout_seconds"], 180)
        self.assertEqual(reviewed[4]["registry_pull_profile"], "public-anonymous-pull")
        self.assertTrue(contract["activation"]["separate_exact_live_cutover_required"])
        self.assertTrue(
            contract["activation"]["rozkalns_cv_private_runtime_config_materialized_during_cutover"]
        )
        self.assertTrue(
            contract["activation"]["rozkalns_cv_existing_persistent_data_reused_in_place"]
        )
        self.assertFalse(contract["activation"]["source_merge_installs_or_enables_runtime"])
        self.assertEqual(contract["activation"]["coloring_pages_source_registration_issue"], 838)
        self.assertTrue(
            contract["activation"]["coloring_pages_target_installation_requires_separate_exact_live_cutover"]
        )
        self.assertTrue(
            contract["activation"]["hermes_target_installation_requires_separate_exact_live_cutover"]
        )
        self.assertTrue(
            contract["activation"]["hermes_private_runtime_config_provisioning_requires_separate_exact_authority"]
        )
        bridge = contract["schema_init_bridge"]
        self.assertEqual(bridge["execution_user"], "rozkalns-simple-deployer")
        self.assertEqual(bridge["docker_state_root"], "/var/lib/rozkalns-simple-deployer")
        self.assertEqual(bridge["exact_preflight_argv"], ["--preflight"])
        self.assertTrue(bridge["post_install_repair_required_after_phase_a_base_b57ed42"])
        self.assertFalse(bridge["post_install_repair_runs_docker_or_data"])

    def test_normative_doc_keeps_activation_separate(self):
        doc = (ROOT / "docs/SIMPLE_DEPLOY_HOST_V1.md").read_text(encoding="utf-8")
        self.assertIn("Phase A install-only completed", doc)
        self.assertIn("Phase B is stopped pre-mutation", doc)
        self.assertIn("Phase-B post-install execution/state correction", doc)
        self.assertIn("separate exact LIVE authorization", doc)
        self.assertIn("execution_enabled: true", doc)
        self.assertIn("rozkalns-weather-public-rpi5", doc)
        self.assertIn("hermes-deals", doc)
        self.assertIn("Target adoption remains a tracked source review", doc)
        self.assertIn("Source readiness is not LIVE authority", doc)
        self.assertIn("Weather private-home configuration transition (#804)", doc)
        self.assertIn("/etc/rozkalns-simple-deployer/private/rozkalns-weather-private-home.env", doc)

    def test_weather_private_home_compose_and_cutover_are_fail_closed(self):
        compose = (ROOT / "ops/deploy/simple-deploy-compose/rozkalns-weather-public.yml").read_text(encoding="utf-8")
        self.assertEqual(compose.count("/etc/rozkalns-simple-deployer/private/rozkalns-weather-private-home.env"), 4)
        self.assertEqual(compose.count("WEATHER_RUNTIME_MODE: private-home"), 4)
        self.assertEqual(compose.count("WEATHER_RUNTIME_MODE: public-only"), 1)
        self.assertNotIn("GOOGLE_CLOUD_PROJECT", compose)
        self.assertNotIn("WEATHERNEXT_BIGQUERY_DATASET", compose)

        contract = json.loads((ROOT / "ops/deploy/weather-private-home-cutover-v1.json").read_text())
        self.assertEqual(contract["issue"], 812)
        self.assertFalse(contract["execution_enabled"])
        self.assertEqual(contract["target_alias"], "rozkalns-weather-public-rpi5")
        self.assertEqual(contract["candidate_release"]["source_sha"], "f658041dfcd6f84994594ddac776b3cf9702e174")
        self.assertEqual(contract["candidate_release"]["image_digest"], "sha256:fc40d6e824be1d0e0783b060f51d9a2a2d1dafdd0b0a3861b39ffdbadcd0dcc6")
        self.assertEqual(contract["protected_runtime_config"]["path"], "/etc/rozkalns-simple-deployer/private/rozkalns-weather-private-home.env")
        self.assertEqual(contract["protected_runtime_config"]["exact_allowed_keys"], ["HOME_LAT", "HOME_LON"])
        self.assertTrue(contract["protected_runtime_config"]["exact_key_set_required"])
        self.assertTrue(contract["same_digest_transition"]["force_recreate_required"])
        self.assertEqual(contract["same_digest_transition"]["fixed_service"], "weather")
        self.assertTrue(contract["failure_semantics"]["fail_closed"])
        self.assertFalse(contract["source_only_state"]["live_authorized"])

        parent = contract["protected_runtime_config"]["parent_directory"]
        self.assertEqual(parent["path"], "/etc/rozkalns-simple-deployer/private")
        self.assertEqual(parent["required_owner"], "root")
        self.assertEqual(parent["required_group"], "rozkalns-simple-deployer")
        self.assertEqual(parent["required_mode"], "0750")
        self.assertEqual(parent["allowed_initial_state"], "absent_or_exact_metadata")
        self.assertTrue(parent["recursive_owner_or_permission_change_forbidden"])

        ingest = contract["recurring_ingest_quiesce"]
        self.assertEqual(ingest["timer_unit"], "rozkalns-weather-public-ingest.timer")
        self.assertEqual(ingest["service_unit"], "rozkalns-weather-public-ingest.service")
        self.assertEqual(ingest["pre_mutation_required_timer_enabled_state"], "enabled")
        self.assertEqual(ingest["pre_mutation_required_timer_active_state"], "active")
        self.assertEqual(ingest["pre_mutation_required_service_active_state"], "inactive")
        self.assertTrue(ingest["active_ingest_service_must_not_be_stopped_or_killed_by_cutover"])
        self.assertTrue(ingest["timer_stop_required_before_first_config_or_compose_mutation"])
        self.assertEqual(ingest["post_stop_required_timer_active_state"], "inactive")
        self.assertEqual(ingest["post_stop_required_service_active_state"], "inactive")
        self.assertFalse(ingest["reenable_during_config_cutover"])

        failure = contract["failure_semantics"]
        self.assertTrue(failure["weather_ingest_timer_remains_quiesced_after_successful_phase_a"])
        self.assertTrue(failure["generic_timer_reenable_is_final_phase_a_mutation"])
        self.assertEqual(
            failure["generic_timer_reenable_failure_or_verification_ambiguity"],
            "preserve_observed_states_and_stop_no_cleanup",
        )
        self.assertTrue(failure["automatic_weather_ingest_start_forbidden"])

        self.assertIn("stop-weather-ingest-timer", contract["ordered_steps"])
        self.assertIn(
            "verify-weather-ingest-timer-enabled-inactive-and-service-inactive",
            contract["ordered_steps"],
        )
        self.assertIn(
            "stop-or-kill-active-weather-ingest-service",
            contract["forbidden_operations"],
        )
        self.assertIn(
            "recursive-private-config-directory-permission-or-ownership-change",
            contract["forbidden_operations"],
        )

        ingest = contract["recurring_ingest_quiesce"]
        self.assertFalse(ingest["reenable_during_config_cutover"])
        self.assertEqual(ingest["final_required_timer_enabled_state"], "enabled")
        self.assertEqual(ingest["final_required_timer_active_state"], "inactive")
        self.assertEqual(ingest["final_required_service_active_state"], "inactive")
        self.assertEqual(
            contract["ordered_steps"][-3:],
            [
                "start-generic-simple-deployer-timer",
                "verify-generic-simple-deployer-timer-enabled-active-and-service-inactive",
                "verify-weather-ingest-timer-remains-enabled-inactive-and-service-inactive",
            ],
        )
        self.assertIn(
            "start-weather-ingest-timer-during-config-cutover",
            contract["forbidden_operations"],
        )

        rendered = json.dumps(contract, sort_keys=True)
        self.assertNotIn("HOME_LAT=", rendered)
        self.assertNotIn("HOME_LON=", rendered)

    def test_weather_private_home_data_activation_is_separately_gated(self):
        contract = json.loads(
            (ROOT / "ops/deploy/weather-private-home-data-activation-v1.json").read_text()
        )
        self.assertEqual(contract["issue"], 812)
        self.assertFalse(contract["execution_enabled"])
        self.assertEqual(contract["phase"], "B")
        self.assertEqual(
            contract["candidate_release"]["source_sha"],
            "f658041dfcd6f84994594ddac776b3cf9702e174",
        )
        self.assertEqual(
            contract["candidate_release"]["image_digest"],
            "sha256:fc40d6e824be1d0e0783b060f51d9a2a2d1dafdd0b0a3861b39ffdbadcd0dcc6",
        )
        self.assertTrue(
            contract["authority"]["phase_a_authority_does_not_authorize_phase_b"]
        )
        self.assertTrue(
            contract["authority"]["explicit_production_data_write_authority_required"]
        )
        self.assertTrue(
            contract["authority"]["explicit_standing_recurring_write_authority_required"]
        )
        self.assertEqual(
            contract["first_ingest"]["argv"],
            ["--ingest-once"],
        )
        self.assertEqual(
            contract["post_ingest_read_only_verification"]["required_forecast_providers"],
            ["icon_d2", "ecmwf_ifs", "ecmwf_aifs"],
        )
        self.assertTrue(
            contract["recurring_activation"]["persistent_timer_may_trigger_immediate_catchup"]
        )
        self.assertTrue(
            contract["recurring_activation"]["standing_recurring_production_write_authority_required"]
        )
        self.assertFalse(contract["source_only_state"]["live_authorized"])
        self.assertFalse(
            contract["source_only_state"]["production_data_write_authorized"]
        )
        rendered = json.dumps(contract, sort_keys=True)
        self.assertNotIn("HOME_LAT=", rendered)
        self.assertNotIn("HOME_LON=", rendered)


class SourceBoundaryTests(unittest.TestCase):
    def test_cli_surface_has_no_runtime_image_path_service_or_command_inputs(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertIn('group.add_argument("--all"', source)
        self.assertIn('group.add_argument("--target"', source)
        for forbidden in ('add_argument("--image"', 'add_argument("--path"', 'add_argument("--service"', 'add_argument("--command"', 'shell=True', 'sudo '):
            self.assertNotIn(forbidden, source)

    def test_ordinary_mutation_surface_excludes_destructive_compose_actions(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertNotIn('"down"', source)
        self.assertNotIn('"volume", "rm"', source)
        self.assertNotIn('"systemctl"', source)
        self.assertNotIn('"docker", "login"', source)

    def test_systemd_source_is_not_privileged_root_service(self):
        unit = (ROOT / "ops/systemd/rozkalns-simple-deployer.service").read_text(encoding="utf-8")
        self.assertIn("User=rozkalns-simple-deployer", unit)
        self.assertIn("NoNewPrivileges=true", unit)
        self.assertIn("ProtectSystem=strict", unit)
        self.assertNotIn("User=root", unit)
        self.assertNotIn("LoadCredential=", unit)



# Exercise the exact shared classifier with a local synthetic Git history.
import subprocess
from types import SimpleNamespace as NS
sys.path.insert(0, str(ROOT))
from ops.lib.deploy_executor import private_release_admission as a
from ops.lib.deploy_executor import release_classifier as rc


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Synthetic')
        self.git('config', 'user.email', 'synthetic@example.com')
        self.git('config', 'commit.gpgsign', 'false')
        base = self.commit('app.py', 'old')
        head = self.commit('app.py', 'new')
        self.base = rc.Identity('example/service', 'test-target', base, 'sha256:' + 'a'*64)
        self.candidate = rc.Identity('example/service', 'test-target', head, 'sha256:' + 'b'*64)
        self.target = NS(consumer_repository=self.base.repository, target_alias=self.base.target,
                         image='ghcr.io/example/service', registry_pull_profile='private-read-only',
                         shared_workflow_sha=a.CLASSIFIER_REVISION,
                         private_candidate=NS(digest=self.candidate.digest, source_sha=head),
                         compose=NS(project='test', file='test.yml', service='web'),
                         persistent_volumes=('test_data',), health=NS(readiness_state='required'))
        self.metadata = NS(digest=self.candidate.digest, source_sha=head,
                           shared_workflow_sha=a.CLASSIFIER_REVISION)
        self.prior = dict(result='SUCCESS', mutation_started=True, consumer_repository=self.base.repository,
                          registry_pull_profile='private-read-only', shared_workflow_sha=a.CLASSIFIER_REVISION,
                          image_ref=self.target.image+'@'+self.base.digest, consumer_source_sha=base,
                          deployed_digest=self.base.digest, compose=dict(project='test', file='test.yml', service='web'),
                          persistent_volumes=['test_data'], health=dict(liveness='PASS', readiness='PASS'))
        self.state = NS(last_success=mock.Mock(return_value=self.prior))
        self.policy = rc.ReviewedPolicy(self.base.repository, self.base.target, ('app.py',), ('README.md',))
        self.checkout = mock.Mock(return_value=self.repo)
        self.observe = mock.Mock(return_value=self.base)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], stderr=subprocess.DEVNULL).decode().strip()

    def commit(self, name, text):
        (self.repo/name).write_text(text)
        self.git('add', '--', name)
        self.git('commit', '-qm', 'synthetic')
        return self.git('rev-parse', 'HEAD')

    def decision(self, **overrides):
        args = dict(checkout=self.checkout, observe_running=self.observe, policy=self.policy,
                    policy_digest=self.policy.digest())
        args.update(overrides)
        return a.admit(self.target, self.metadata, self.state, **args)

    def test_real_shared_classifier(self):
        self.assertEqual(self.decision(), rc.AUTO_DEPLOY_SAFE)
        self.assertEqual(self.observe.call_count, 2)
        self.checkout.assert_called_once_with(self.target, self.metadata)

    def test_missing_receipt_or_checkout(self):
        self.assertEqual(self.decision(checkout=None), rc.MANUAL_ROLLOUT_REQUIRED)
        self.state.last_success.return_value = None
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)
        self.checkout.assert_not_called()

    def test_receipt_mismatch(self):
        self.prior['consumer_repository'] = 'example/other'
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)
        self.checkout.assert_not_called()

    def test_policy_or_candidate_mismatch(self):
        self.assertEqual(self.decision(policy_digest='sha256:'+'c'*64), rc.MANUAL_ROLLOUT_REQUIRED)
        self.metadata.digest = self.base.digest
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)
        self.checkout.assert_not_called()

    def test_runtime_drift(self):
        self.observe.side_effect = [self.base, self.candidate]
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)

    def test_receipt_drift(self):
        self.state.last_success.side_effect = [self.prior, dict(self.prior, result='FAILED')]
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)

    def test_replayed_checkout(self):
        self.git('checkout', '-q', self.base.source_sha)
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)

    def test_unknown_class_and_pin_mismatch(self):
        with mock.patch.object(rc, 'classify', return_value=rc.Classification('UNKNOWN', '', self.base, self.candidate, self.policy.digest())):
            self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)
        with mock.patch.object(a, 'CLASSIFIER_SHA256', '0'*64):
            self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)

    def test_public_isolation(self):
        self.target.registry_pull_profile = 'public-anonymous-pull'
        self.assertEqual(self.decision(), rc.MANUAL_ROLLOUT_REQUIRED)
        self.checkout.assert_not_called()

    def test_no_deploy_and_sensitive(self):
        self.metadata.source_sha = self.commit('README.md', 'docs')
        self.target.private_candidate.source_sha = self.metadata.source_sha
        self.assertEqual(self.decision(), rc.AUTO_DEPLOY_SAFE)
        self.metadata.source_sha = self.commit('schema.sql', 'synthetic')
        self.target.private_candidate.source_sha = self.metadata.source_sha
        self.assertEqual(self.decision(), rc.DB_HOST_APPLY_REQUIRED)
        self.git('checkout', '-q', self.base.source_sha)
        self.metadata.source_sha = self.base.source_sha
        self.target.private_candidate.source_sha = self.base.source_sha
        self.assertEqual(self.decision(), rc.NO_DEPLOY)


# Reuse the pinned source App with a reviewed synthetic private repository.
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from ops.lib.deploy_executor import private_source_history as ph
from ops.lib.deploy_executor import p9_source_auth as pa
from ops.lib.deploy_executor.github_app_auth import RawResponse
from ops.lib.deploy_executor.transport import InstallationToken


class PrivateSourceHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.key = self.root / "synthetic.pem"
        self.key.write_bytes(b"x" * 512)
        self.key.chmod(0o600)
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Synthetic")
        self.git("config", "user.email", "synthetic@example.com")
        self.git("config", "commit.gpgsign", "false")
        self.base = self.commit("first")
        self.head = self.commit("second")
        self.binding = ph.ReviewedPrivateSource("test-target", pa.OWNER_LOGIN + "/example-private-source", 42)
        self.metadata = NS(source_sha=self.head, digest=DIGEST_A, shared_workflow_sha=SHARED_SHA)
        self.target = NS(target_alias=self.binding.target_alias, consumer_repository=self.binding.repository,
                         registry_pull_profile="private-read-only", shared_workflow_sha=SHARED_SHA,
                         private_candidate=NS(source_sha=self.head, digest=DIGEST_A))
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        self.calls = []
        self.mint = None
        self.install_status = 200
        self.token_overrides = {}
        self.repo_overrides = {}
        self.token_value = "synthetic-" + "x" * 40

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       stderr=subprocess.DEVNULL).decode().strip()

    def commit(self, value):
        (self.repo / "app.py").write_text(value)
        self.git("add", "app.py")
        self.git("commit", "-qm", "synthetic")
        return self.git("rev-parse", "HEAD")

    def request(self, method, path, headers, body):
        self.calls.append((method, path))
        date = {"date": format_datetime(self.now, usegmt=True)}
        permissions = {"actions": "read", "contents": "read", "metadata": "read"}
        if method == "GET" and path == "/repos/" + self.binding.repository + "/installation":
            return RawResponse(self.install_status, date, dict(
                id=pa.SOURCE_INSTALLATION_ID, app_id=pa.SOURCE_APP_ID, target_id=pa.OWNER_ID,
                target_type=pa.OWNER_TYPE, repository_selection="selected", permissions=permissions,
                account=dict(id=pa.OWNER_ID, login=pa.OWNER_LOGIN, type=pa.OWNER_TYPE)))
        if method == "POST" and path == f"/app/installations/{pa.SOURCE_INSTALLATION_ID}/access_tokens":
            self.mint = json.loads(body)
            payload = dict(token=self.token_value, expires_at=(self.now + timedelta(hours=1)).isoformat(),
                           repository_selection="selected", permissions=permissions,
                           repositories=[dict(id=self.binding.repository_id, full_name=self.binding.repository)])
            payload.update(self.token_overrides)
            return RawResponse(201, date, payload)
        if method == "GET" and path == "/repos/" + self.binding.repository:
            payload = dict(id=self.binding.repository_id, full_name=self.binding.repository,
                           private=True, visibility="private", default_branch="main")
            payload.update(self.repo_overrides)
            return RawResponse(200, date, payload)
        raise AssertionError("unexpected synthetic source request")

    def provider(self, target=None, binding=None):
        return ph.PrivateSourceInstallationTokenProvider(
            target=self.target if target is None else target,
            binding=self.binding if binding is None else binding, private_key=self.key,
            requester=self.request, signer=lambda payload, key: b"synthetic-signature")

    def test_p9_mint_is_narrow_and_legacy_allowlist_unchanged(self):
        provider = self.provider()
        self.assertIs(provider.get_installation_token(), provider.get_installation_token())
        self.assertEqual(self.mint, {"repository_ids": [42], "permissions": {"actions": "read", "contents": "read"}})
        self.assertEqual(self.calls, [
            ("GET", "/repos/" + self.binding.repository + "/installation"),
            ("POST", f"/app/installations/{pa.SOURCE_INSTALLATION_ID}/access_tokens")])
        self.assertNotIn(self.binding.repository, pa.SOURCE_REPOSITORIES)
        with self.assertRaises(pa.P9SourceAuthError):
            pa.P9SourceInstallationTokenProvider(repository=self.binding.repository, private_key=self.key)

    def test_binding_and_public_target_rejected(self):
        for changes in ({"target_alias": "other"}, {"consumer_repository": pa.OWNER_LOGIN + "/other"},
                        {"registry_pull_profile": "public-anonymous-pull"}):
            with self.subTest(changes=changes):
                with self.assertRaises(pa.P9SourceAuthError):
                    self.provider(target=NS(**(vars(self.target) | changes)))
        with self.assertRaises(pa.P9SourceAuthError):
            self.provider(binding=ph.ReviewedPrivateSource(self.binding.target_alias, self.binding.repository, 0))
        self.assertEqual(self.calls, [])

    def test_denied_installation_and_expired_token_fail_closed(self):
        self.install_status = 404
        with self.assertRaises(pa.P9SourceTokenStageError):
            self.provider().get_installation_token()
        self.assertIsNone(self.mint)
        provider = self.provider()
        provider._cached_token = InstallationToken(self.token_value, expires_at=self.now + timedelta(seconds=30))
        with self.assertRaisesRegex(pa.P9SourceAuthError, "insufficient lifetime"):
            provider.get_installation_token()

    def test_mismatched_or_broader_token_scope_denied(self):
        for overrides in (
            {"permissions": {"contents": "write", "actions": "read"}},
            {"repositories": [{"id": 43, "full_name": self.binding.repository}]},
            {"repositories": [{"id": 42, "full_name": self.binding.repository}, None]},
        ):
            with self.subTest(overrides=overrides):
                self.token_overrides = overrides
                with self.assertRaises(pa.P9SourceTokenStageError):
                    self.provider().get_installation_token()

    def test_repository_identity_and_candidate_are_required_before_fetch(self):
        for changes in ({"private": False}, {"visibility": "public"}, {"id": 43}, {"default_branch": "other"}):
            self.repo_overrides = changes
            with self.subTest(changes=changes), mock.patch.object(ph.subprocess, "run") as run:
                with self.assertRaisesRegex(pa.P9SourceAuthError, "identity not verified"):
                    with self.provider().history(self.target, self.metadata):
                        self.fail("unexpected history")
                run.assert_not_called()
        self.metadata.source_sha = self.base
        with mock.patch.object(ph.subprocess, "run") as run:
            with self.assertRaisesRegex(pa.P9SourceAuthError, "candidate mismatch"):
                with self.provider().history(self.target, self.metadata):
                    self.fail("unexpected history")
            run.assert_not_called()

    def offline_fetch(self):
        real_run = subprocess.run
        def run(argv, **kwargs):
            if "fetch" in argv:
                self.assertIn("https://github.com/" + self.binding.repository + ".git", argv)
                self.assertIn("refs/heads/main:refs/heads/main", argv)
                self.assertIn("--no-recurse-submodules", argv)
                self.assertNotIn("--depth", argv)
                self.assertNotIn(self.token_value, " ".join(argv))
                self.assertEqual(kwargs["env"]["GIT_ALLOW_PROTOCOL"], "https")
                self.assertEqual(kwargs["env"]["GIT_CONFIG_VALUE_0"], "false")
                self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
                self.assertEqual(kwargs["env"]["GIT_CONFIG_KEY_1"], "http.https://github.com/.extraHeader")
                import base64
                name, scheme, value = kwargs["env"]["GIT_CONFIG_VALUE_1"].split(" ")
                self.assertEqual((name, scheme), ("Authorization:", "Basic"))
                self.assertEqual(base64.b64decode(value, validate=True).decode("ascii"),
                                 "x-access-token:" + self.token_value)
                self.assertEqual(kwargs["env"]["GIT_CONFIG_VALUE_2"], "")
                # Substitute only the transport in this offline synthetic test.
                argv = [str(self.repo) if arg.startswith("https://github.com/") else arg for arg in argv]
                kwargs["env"] = {k: v for k, v in kwargs["env"].items()
                                 if not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
                                 and k != "GIT_CONFIG_COUNT"}
                kwargs["env"]["GIT_ALLOW_PROTOCOL"] = "file"
            return real_run(argv, **kwargs)
        return mock.patch.object(ph.subprocess, "run", side_effect=run)

    def test_exact_bare_history_works_with_shared_classifier(self):
        with self.offline_fetch():
            with self.provider().history(self.target, self.metadata) as repo:
                self.assertTrue(repo.is_dir())
                config = (repo / "config").read_text().lower()
                self.assertIn("bare = true", config)
                self.assertNotIn("extraheader", config)
                self.assertNotIn(self.token_value, config)
                self.assertFalse((repo / "FETCH_HEAD").exists())
                baseline = rc.Identity(self.binding.repository, self.binding.target_alias, self.base, DIGEST_B)
                candidate = rc.Identity(self.binding.repository, self.binding.target_alias, self.head, DIGEST_A)
                policy = rc.ReviewedPolicy(self.binding.repository, self.binding.target_alias, ("app.py",), ())
                result = rc.classify(repo, receipt=rc.DeployedReceipt(baseline, "SUCCEEDED"),
                                     expected_baseline=baseline, candidate=candidate, expected_candidate=candidate,
                                     policy=policy, expected_policy_digest=policy.digest())
                self.assertEqual(result.classification, rc.AUTO_DEPLOY_SAFE)
            self.assertFalse(repo.exists())

    def test_stale_candidate_main_fails_closed(self):
        self.metadata.source_sha = self.base
        self.target.private_candidate.source_sha = self.base
        with self.offline_fetch():
            with self.assertRaisesRegex(pa.P9SourceAuthError, "main identity or history mismatch"):
                with self.provider().history(self.target, self.metadata):
                    self.fail("stale main accepted")

from datetime import datetime, timezone
from ops.lib.deploy_executor.private_internal_health import valid_internal_health


class PrivateInternalHealthEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.identity = dict(container_id='a' * 64, image_id='sha256:' + 'b' * 64,
            image_ref='ghcr.io/example-owner/example-app@sha256:' + 'c' * 64,
            source_sha='d' * 40, healthcheck_sha256='e' * 64)
        self.now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.evidence = dict(self.identity, running=True, paused=False, restarting=False,
            dead=False, status='healthy', failing_streak=0, last_exit_code=0,
            started_at='2026-01-01T11:58:00Z', last_start='2026-01-01T11:59:49.123456789Z',
            last_end='2026-01-01T11:59:50Z')

    def check(self, **changes):
        return valid_internal_health(dict(self.evidence, **changes), **self.identity,
                                     now=self.now, max_age_seconds=30)

    def test_exact_fresh_healthy_snapshot(self):
        self.assertTrue(self.check())

    def test_identity_and_check_drift(self):
        for key in self.identity:
            with self.subTest(key=key):
                self.assertFalse(self.check(**{key: 'wrong'}))

    def test_unhealthy_absent_or_starting(self):
        for status in ('unhealthy', 'starting', None, ''):
            self.assertFalse(self.check(status=status))
        self.assertFalse(self.check(last_exit_code=1))
        self.assertFalse(self.check(failing_streak=1))
        self.assertFalse(self.check(last_exit_code=False))

    def test_inactive_or_restarting(self):
        for change in (dict(running=False), dict(running=1), dict(paused=True),
                       dict(restarting=True), dict(dead=True)):
            self.assertFalse(self.check(**change))

    def test_stale_future_or_prior_container_check(self):
        for change in (dict(last_end='2026-01-01T11:59:00Z', last_start='2026-01-01T11:58:59Z'),
                       dict(last_end='2026-01-01T12:00:01Z'),
                       dict(started_at='2026-01-01T11:59:51Z'),
                       dict(last_start='2026-01-01T11:59:51Z'),
                       dict(last_end='not-a-time')):
            self.assertFalse(self.check(**change))

    def test_no_extra_or_missing_fields(self):
        self.assertFalse(self.check(output='synthetic diagnostic'))
        missing = dict(self.evidence)
        del missing['last_exit_code']
        self.assertFalse(valid_internal_health(missing, **self.identity, now=self.now,
                                              max_age_seconds=30))

    def test_no_unbounded_freshness_or_short_identity(self):
        for max_age in (0, 301, True):
            self.assertFalse(valid_internal_health(self.evidence, **self.identity,
                                                  now=self.now, max_age_seconds=max_age))
        short = dict(self.identity, container_id='a' * 12)
        self.assertFalse(valid_internal_health(dict(self.evidence, **short), **short,
                                              now=self.now, max_age_seconds=30))


if __name__ == "__main__":
    unittest.main(verbosity=2)
