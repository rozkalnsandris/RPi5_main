#!/usr/bin/env python3
"""Audit and run retired Weather source only from reviewed Git history."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "dd798c039ec56160d86bfad15b171aba6ac68f04"
PRIVATE_MANIFEST = "ci/retired-weather-private-v1.json"
PUBLIC_MANIFEST = "ci/retired-weather-public-v1.json"
SIMPLE_MANIFEST = "ci/retired-weather-simple-v1.json"
SIMPLE_CONTRACTS = (
    "ops/contracts/weather-public-rebind-execution-v1.json",
    "ops/deploy/simple-deploy-installer-v1.json",
    "ops/deploy/simple-deploy-weather-data-v1.json",
    "ops/deploy/simple-deploy-weather-schema-init-v1.json",
    "ops/deploy/weather-private-home-cutover-v1.json",
    "ops/deploy/weather-private-home-data-activation-v1.json",
)
PUBLIC_FIXTURE = "tests/fixtures/deploy_executor/executor-operations-before-weather-retirement.json"
SOURCE_PATHS = (".agents", ".github", ".vscode", "ci", "docs", "ops", "scripts", "tests",
                "AGENTS.md", "Makefile", "README.md", "SECURITY.md", "renovate.json")
EXCLUDED_PATHS = (":(exclude,glob)**/.env*", ":(exclude,glob)**/secrets/**",
                  ":(exclude,glob)**/credentials/**")


def git(repo: Path, *args: str, **kwargs):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)


def tree_paths(repo: Path, ref: str) -> set[str]:
    return set(filter(None, git(repo, "ls-tree", "-r", "--name-only", "-z", ref).stdout.decode().split("\0")))


def grep_paths(repo: Path, ref: str, patterns: list[str], paths: tuple[str, ...], *, literal: bool = False) -> list[str]:
    arguments = ["--fixed-strings"] if literal else ["-i"]
    result = subprocess.run(
        ["git", "-C", str(repo), "grep", "--full-name", "-I", "-l", "-z", *arguments,
         *(item for pattern in patterns for item in ("-e", pattern)), ref, "--", *paths, *EXCLUDED_PATHS],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode not in (0, 1):
        result.check_returncode()
    prefix = ref + ":"
    matches = [path for path in result.stdout.decode().split("\0") if path]
    if any(not path.startswith(prefix) for path in matches):
        raise ValueError("unexpected Git grep path format")
    return sorted(path.removeprefix(prefix) for path in matches)


def inventory(repo: Path, ref: str) -> tuple[list[str], list[str]]:
    # Inspect committed source only; never emit matching lines or runtime data.
    named = sorted(path for path in tree_paths(repo, ref) if "weather" in path.casefold())
    references = [path for path in grep_paths(repo, ref, ["weather"], SOURCE_PATHS)
                  if "weather" not in path.casefold()]
    return named, references


def private_inventory(repo: Path, snapshot: str) -> list[str]:
    payload = json.loads((repo / PRIVATE_MANIFEST).read_text(encoding="utf-8"))
    if payload.get("schema") != "rpi5.retired-weather-private.v1" or payload.get("snapshot") != snapshot:
        raise ValueError("retired private source manifest identity mismatch")
    paths = payload["files"]
    if not isinstance(paths, list) or not paths or paths != sorted(set(paths)):
        raise ValueError("retired private source manifest must contain unique sorted paths")
    if not set(paths) <= tree_paths(repo, snapshot):
        raise ValueError("retired private source missing from historical snapshot")
    remaining = set(paths) & tree_paths(repo, "HEAD")
    if remaining:
        raise ValueError(f"retired private source remains tracked: {sorted(remaining)}")
    # Check literal file references and imports in the remaining executable source.
    # Historical documentation is retained but is not current deployment authority.
    patterns = sorted({Path(path).name for path in paths} |
                      {Path(path).stem for path in paths if path.startswith("ops/lib/") and path.endswith(".py")})
    references = grep_paths(repo, "HEAD", patterns, (
        ".github", "ci", "ops", "scripts", "tests", "Makefile", f":(exclude,literal){PRIVATE_MANIFEST}",
    ), literal=True)
    if references:
        raise ValueError(f"retired private source referenced by current files: {references}")
    return paths


def public_inventory(repo: Path, snapshot: str, *, mode: str = "public") -> tuple[list[str], list[str]]:
    manifest, schema = {
        "public": (PUBLIC_MANIFEST, "rpi5.retired-weather-public.v1"),
        "simple": (SIMPLE_MANIFEST, "rpi5.retired-weather-simple.v1"),
    }[mode]
    payload = json.loads((repo / manifest).read_text(encoding="utf-8"))
    if payload.get("schema") != schema or payload.get("snapshot") != snapshot:
        raise ValueError(f"retired {mode} source manifest identity mismatch")
    paths, tests = payload["files"], payload["tests"]
    if not paths or paths != sorted(set(paths)):
        raise ValueError("retired public source paths must be unique and sorted")
    if not tests or len(tests) != len(set(tests)) or not set(tests) <= set(paths):
        raise ValueError("invalid historical public test selection")
    if any(not path.startswith("tests/test-") or not path.endswith(".py") for path in tests):
        raise ValueError("invalid historical public test path")
    historical = tree_paths(repo, snapshot)
    if not set(paths) <= historical:
        raise ValueError("retired public source missing from historical snapshot")
    remaining = set(paths) & tree_paths(repo, "HEAD")
    if remaining:
        raise ValueError(f"retired public source remains tracked: {sorted(remaining)}")
    # The sole shared historical registry fixture is data for negative/legacy tests,
    # not an active registry. Its exact bytes must remain unchanged.
    exclusions = [f":(exclude,literal){manifest}"]
    if mode == "simple":
        # Shared historical contracts keep their exact reviewed bytes. They are
        # evidence, never authority to reinstall removed Weather components.
        for path in SIMPLE_CONTRACTS:
            if path not in historical or git(repo, "rev-parse", f"HEAD:{path}").stdout != git(repo, "rev-parse", f"{snapshot}:{path}").stdout:
                raise ValueError(f"historical Weather contract drifted: {path}")
            exclusions.append(f":(exclude,literal){path}")
    elif PUBLIC_FIXTURE in historical:
        if git(repo, "rev-parse", f"HEAD:{PUBLIC_FIXTURE}").stdout != git(repo, "rev-parse", f"{snapshot}:{PUBLIC_FIXTURE}").stdout:
            raise ValueError("historical executor fixture drifted")
        exclusions.append(f":(exclude,literal){PUBLIC_FIXTURE}")
    patterns = set()
    units = []
    for path in paths:
        name = Path(path)
        if mode == "simple" and path.startswith("ops/systemd/"):
            # Current shared tests may assert historical unit names as metadata,
            # but must not read absent unit sources or wire them into deployment.
            patterns.add(path)
            units.append(name.name)
        else:
            patterns.add(name.parent.name if name.name == "__init__.py" else name.name)
        if (path.startswith("ops/lib/") or (mode == "simple" and path.startswith("scripts/"))) and name.suffix == ".py" and name.name != "__init__.py":
            patterns.add(name.stem)
    references = grep_paths(repo, "HEAD", sorted(patterns), (
        ".github", "ci", "ops", "scripts", "tests", "Makefile", *exclusions,
    ), literal=True)
    if units:
        references += grep_paths(repo, "HEAD", units, (
            ".github", "ci", "ops", "scripts", "Makefile", *exclusions,
        ), literal=True)
    if references:
        raise ValueError(f"retired {mode} source referenced by current files: {sorted(set(references))}")
    return paths, tests


def run_snapshot(repo: Path, mode: str, snapshot: str = SNAPSHOT) -> None:
    commands = {
        "group": [["scripts/run-validation-group.py", "weather"]],
        "legacy": [["scripts/targeted_legacy_regressions.py"]],
    }
    if mode == "private":
        paths = private_inventory(repo, snapshot)
        selected = [path for path in paths if path.startswith("tests/test") and path.endswith(".py")]
        if not selected:
            raise ValueError("no historical private tests selected")
        commands[mode] = [[path] for path in selected]
    if mode in ("public", "simple"):
        paths, selected = public_inventory(repo, snapshot, mode=mode)
        commands[mode] = [[path] for path in selected]
    git(repo, "merge-base", "--is-ancestor", snapshot, "HEAD")
    with tempfile.TemporaryDirectory(prefix="retired-weather-test-") as temporary:
        checkout = Path(temporary) / "reviewed"
        # The retired standalone CI jobs used ordinary checkout permissions.
        # Normalize only this synthetic historical checkout, not the current tree.
        git(repo, "worktree", "add", "--detach", str(checkout), snapshot,
            umask=0o022 if mode == "private" else 0o077)
        try:
            if git(checkout, "rev-parse", "HEAD").stdout.decode().strip() != snapshot:
                raise ValueError("historical checkout identity mismatch")
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            env.pop("VALIDATE_BASE", None)
            if mode in ("private", "public", "simple"):
                for path in paths:
                    if path.startswith(("ops/lib/", "ops/recovery/", "scripts/")) and path.endswith(".py"):
                        compile((checkout / path).read_bytes(), path, "exec")
                    elif path.startswith("ops/bin/"):
                        source = (checkout / path).read_bytes()
                        shebang = source.splitlines()[0]
                        if shebang.startswith(b"#!") and b"python" in shebang:
                            compile(source, path, "exec")
                        else:
                            subprocess.run(["bash", "-n", str(checkout / path)], check=True)
            for command in commands[mode]:
                print(f"historical {snapshot}: {' '.join(command)}", flush=True)
                subprocess.run([sys.executable, *command], cwd=checkout, env=env,
                               check=True, umask=0o022)
        finally:
            # This path is solely the temporary synthetic checkout created above.
            git(repo, "worktree", "remove", "--force", str(checkout))
    if mode in ("private", "public", "simple"):
        print(f"Retired Weather {mode} historical tests: PASS ({len(commands[mode])} commands)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "group", "legacy", "private", "public", "simple"))
    args = parser.parse_args()
    if args.mode == "audit":
        named, references = inventory(ROOT, SNAPSHOT)
        print(f"WEATHER_SNAPSHOT={SNAPSHOT} NAMED={len(named)} CROSS_REFERENCES={len(references)}")
        for path in references:
            print(f"WEATHER_REFERENCE={path}")
    else:
        run_snapshot(ROOT, args.mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
