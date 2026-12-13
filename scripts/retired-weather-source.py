#!/usr/bin/env python3
"""Audit and run retired Weather source only from reviewed Git history."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "dd798c039ec56160d86bfad15b171aba6ac68f04"
SOURCE_PATHS = (".agents", ".github", ".vscode", "ci", "docs", "ops", "scripts", "tests",
                "AGENTS.md", "Makefile", "README.md", "SECURITY.md", "renovate.json")
EXCLUDED_PATHS = (":(exclude,glob)**/.env*", ":(exclude,glob)**/secrets/**",
                  ":(exclude,glob)**/credentials/**")


def git(repo: Path, *args: str, **kwargs):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)


def inventory(repo: Path, ref: str) -> tuple[list[str], list[str]]:
    # Inspect committed source only; never emit matching lines or runtime data.
    paths = git(repo, "ls-tree", "-r", "--name-only", "-z", ref).stdout.decode().split("\0")
    named = sorted(path for path in paths if "weather" in path.casefold())
    result = subprocess.run(
        ["git", "-C", str(repo), "grep", "--full-name", "-I", "-l", "-i", "-z",
         "-e", "weather", ref, "--", *SOURCE_PATHS, *EXCLUDED_PATHS],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode not in (0, 1):
        result.check_returncode()
    prefix = ref + ":"
    matches = [path for path in result.stdout.decode().split("\0") if path]
    if any(not path.startswith(prefix) for path in matches):
        raise ValueError("unexpected Git grep path format")
    references = sorted(path.removeprefix(prefix) for path in matches
                        if "weather" not in path.removeprefix(prefix).casefold())
    return named, references


def run_snapshot(repo: Path, mode: str, snapshot: str = SNAPSHOT) -> None:
    commands = {
        "group": ["scripts/run-validation-group.py", "weather"],
        "legacy": ["scripts/targeted_legacy_regressions.py"],
    }
    command = commands[mode]
    git(repo, "merge-base", "--is-ancestor", snapshot, "HEAD")
    with tempfile.TemporaryDirectory(prefix="retired-weather-test-") as temporary:
        checkout = Path(temporary) / "reviewed"
        git(repo, "worktree", "add", "--detach", str(checkout), snapshot, umask=0o077)
        try:
            if git(checkout, "rev-parse", "HEAD").stdout.decode().strip() != snapshot:
                raise ValueError("historical checkout identity mismatch")
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            env.pop("VALIDATE_BASE", None)
            subprocess.run([sys.executable, *command], cwd=checkout, env=env,
                           check=True, umask=0o022)
        finally:
            # This path is solely the temporary synthetic checkout created above.
            git(repo, "worktree", "remove", "--force", str(checkout))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "group", "legacy"))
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
