"""Read-only private admission using the shared classifier; no runtime provider."""
from pathlib import Path
import hashlib

from . import release_classifier as rc

CLASSIFIER_REVISION = "7d1badf502a92fe751d6e3a1a057ef4d9ca0c4f4"
CLASSIFIER_SHA256 = "f29b6bd950b4637116fd5b09e144b03be273e93d2e98573fd8d3d9ce58a6cdae"


def admit(target, metadata, state, *, checkout, observe_running, policy, policy_digest):
    """Called under the existing target lock. Providers must be trusted, fresh
    observations, never candidate inputs. There is deliberately no production provider.
    checkout verifies candidate provenance/exact CI and returns trusted complete Git history.
    """
    manual = rc.MANUAL_ROLLOUT_REQUIRED
    try:
        raw = Path(rc.__file__).read_bytes()
        if hashlib.sha256(raw).hexdigest() != CLASSIFIER_SHA256 or target.registry_pull_profile != "private-read-only":
            return manual
        expected = target.private_candidate
        if (expected is None or metadata.digest != expected.digest
                or metadata.source_sha != expected.source_sha
                or metadata.shared_workflow_sha != target.shared_workflow_sha
                or policy.repository != target.consumer_repository
                or policy.target != target.target_alias or policy.digest() != policy_digest):
            return manual
        prior = state.last_success(target)
        if not prior or prior.get("result") != "SUCCESS" or prior.get("mutation_started") is not True:
            return manual
        if (prior.get("consumer_repository") != target.consumer_repository
                or prior.get("registry_pull_profile") != "private-read-only"
                or prior.get("shared_workflow_sha") != target.shared_workflow_sha
                or prior.get("image_ref") != f"{target.image}@{prior.get('deployed_digest')}"
                or prior.get("compose", {}).get("project") != target.compose.project
                or prior.get("compose", {}).get("file") != target.compose.file
                or prior.get("compose", {}).get("service") != target.compose.service
                or prior.get("persistent_volumes") != list(target.persistent_volumes)
                or prior.get("health", {}).get("liveness") != "PASS"
                or prior.get("health", {}).get("readiness") != (
                    "PASS" if target.health.readiness_state == "required" else "NOT_APPLICABLE")):
            return manual
        baseline = rc.Identity(target.consumer_repository, target.target_alias,
                               prior["consumer_source_sha"], prior["deployed_digest"])
        candidate = rc.Identity(target.consumer_repository, target.target_alias,
                                metadata.source_sha, metadata.digest)
        if (not rc.SHA.fullmatch(baseline.source_sha) or not rc.DIGEST.fullmatch(baseline.digest)
                or not rc.SHA.fullmatch(candidate.source_sha) or not rc.DIGEST.fullmatch(candidate.digest)
                or checkout is None or observe_running(target) != baseline):
            return manual
        repo = checkout(target, metadata)
        if repo is None:
            return manual
        decision = rc.classify(Path(repo), receipt=rc.DeployedReceipt(baseline, "SUCCEEDED"),
                               expected_baseline=baseline, candidate=candidate,
                               expected_candidate=candidate, policy=policy,
                               expected_policy_digest=policy_digest)
        if (decision.baseline != baseline or decision.candidate != candidate
                or decision.policy_digest != policy_digest
                or state.last_success(target) != prior or observe_running(target) != baseline):
            return manual
        return decision.classification if decision.classification in {
            rc.NO_DEPLOY, rc.AUTO_DEPLOY_SAFE, manual, rc.DB_HOST_APPLY_REQUIRED
        } else manual
    except Exception:
        # Do not expose private paths, receipt values or provider diagnostics.
        return manual
