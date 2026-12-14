#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("retired_weather", ROOT / "scripts/retired-weather-source.py")
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory() as raw:
    repo = Path(raw)
    module.git(repo, "init", "-q")
    module.git(repo, "config", "user.name", "Synthetic test")
    module.git(repo, "config", "user.email", "synthetic@example.com")
    files = {
        "ops/weather.py": "pass\n",
        "scripts/consumer.py": "# WEATHERNEXT\n",
        "scripts/.env": "weather\n",
        "evidence/example.txt": "weather\n",
        "scripts/run-validation-group.py": "import sys; assert sys.argv[1:] == ['weather']\n",
        "scripts/targeted_legacy_regressions.py": "import os; assert 'VALIDATE_BASE' not in os.environ\n",
        "tests/test-retired.py": "import os; assert 'VALIDATE_BASE' not in os.environ\n",
        "tests/test-public-retired.py": "import os; assert 'VALIDATE_BASE' not in os.environ\n",
        "ops/lib/obsolete_public/__init__.py": "pass\n",
        "ops/lib/shared/__init__.py": "pass\n",
        module.PUBLIC_FIXTURE: "ops/lib/obsolete_public/__init__.py\n",
    }
    for name, source in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    module.git(repo, "add", "--", *files)
    module.git(repo, "commit", "-qm", "synthetic historical snapshot")
    snapshot = module.git(repo, "rev-parse", "HEAD").stdout.decode().strip()
    named, refs = module.inventory(repo, snapshot)
    assert named == ["ops/weather.py", module.PUBLIC_FIXTURE], named
    assert refs == ["scripts/consumer.py", "scripts/run-validation-group.py"], refs
    (repo / "scripts/run-validation-group.py").write_text("raise SystemExit(7)\n")
    module.git(repo, "add", "--", "scripts/run-validation-group.py")
    manifest = repo / module.PRIVATE_MANIFEST
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({
        "schema": "rpi5.retired-weather-private.v1",
        "snapshot": snapshot,
        "files": ["ops/weather.py", "tests/test-retired.py"],
    }))
    module.git(repo, "rm", "--", "ops/weather.py", "tests/test-retired.py")
    module.git(repo, "add", "--", module.PRIVATE_MANIFEST)
    public_manifest = repo / module.PUBLIC_MANIFEST
    public_manifest.write_text(json.dumps({
        "schema": "rpi5.retired-weather-public.v1",
        "snapshot": snapshot,
        "files": ["ops/lib/obsolete_public/__init__.py", "tests/test-public-retired.py"],
        "tests": ["tests/test-public-retired.py"],
    }))
    module.git(repo, "rm", "--", "ops/lib/obsolete_public/__init__.py", "tests/test-public-retired.py")
    module.git(repo, "add", "--", module.PUBLIC_MANIFEST)
    module.git(repo, "commit", "-qm", "synthetic successor")
    before = module.git(repo, "worktree", "list", "--porcelain").stdout
    previous_umask = os.umask(0o077)
    try:
        module.run_snapshot(repo, "group", snapshot)
        module.run_snapshot(repo, "legacy", snapshot)
        module.run_snapshot(repo, "private", snapshot)
        module.run_snapshot(repo, "public", snapshot)
        assert os.umask(0o077) == 0o077
        try:
            module.run_snapshot(repo, "group", module.git(repo, "rev-parse", "HEAD").stdout.decode().strip())
        except subprocess.CalledProcessError as error:
            assert error.returncode == 7
        else:
            raise AssertionError("failed historical regression accepted")
    finally:
        os.umask(previous_umask)
    assert module.git(repo, "worktree", "list", "--porcelain").stdout == before
    assert module.git(repo, "status", "--porcelain").stdout == b""
    (repo / "scripts/consumer.py").write_text("# stale source reference: ops/weather.py\n")
    module.git(repo, "add", "--", "scripts/consumer.py")
    module.git(repo, "commit", "-qm", "synthetic stale reference")
    try:
        module.private_inventory(repo, snapshot)
    except ValueError as error:
        assert "scripts/consumer.py" in str(error)
    else:
        raise AssertionError("remaining retired source dependency accepted")
    (repo / "scripts/consumer.py").write_text("from obsolete_public import example\n")
    module.git(repo, "add", "--", "scripts/consumer.py")
    module.git(repo, "commit", "-qm", "synthetic public stale reference")
    try:
        module.public_inventory(repo, snapshot)
    except ValueError as error:
        assert "scripts/consumer.py" in str(error)
    else:
        raise AssertionError("remaining retired public dependency accepted")
    module.git(repo, "rm", "--", "scripts/consumer.py")
    (repo / module.PUBLIC_FIXTURE).write_text("drift\n")
    module.git(repo, "add", "--", module.PUBLIC_FIXTURE)
    module.git(repo, "commit", "-qm", "synthetic fixture drift")
    try:
        module.public_inventory(repo, snapshot)
    except ValueError as error:
        assert "historical executor fixture drifted" in str(error)
    else:
        raise AssertionError("historical fixture drift accepted")


# Test the final dedicated SIMPLE-DEPLOY cohort without touching a host.
with tempfile.TemporaryDirectory() as raw:
    repo = Path(raw)
    module.git(repo, "init", "-q")
    module.git(repo, "config", "user.name", "Synthetic test")
    module.git(repo, "config", "user.email", "synthetic@example.com")
    retired = {
        "scripts/obsolete_simple.py": "pass\n",
        "ops/systemd/obsolete-simple.service": "[Service]\n",
        "tests/test-obsolete-simple.py": "import os; assert 'VALIDATE_BASE' not in os.environ\n",
    }
    files = dict(retired)
    files.update({path: '{"historical": "obsolete_simple.py"}\n' for path in module.SIMPLE_CONTRACTS})
    files["tests/test-shared.py"] = "# Historical unit name: obsolete-simple.service\n"
    for name, source in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    module.git(repo, "add", "--", *files)
    module.git(repo, "commit", "-qm", "synthetic simple snapshot")
    snapshot = module.git(repo, "rev-parse", "HEAD").stdout.decode().strip()
    manifest = repo / module.SIMPLE_MANIFEST
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({
        "schema": "rpi5.retired-weather-simple.v1",
        "snapshot": snapshot,
        "files": sorted(retired),
        "tests": ["tests/test-obsolete-simple.py"],
    }))
    module.git(repo, "rm", "--", *retired)
    module.git(repo, "add", "--", module.SIMPLE_MANIFEST)
    module.git(repo, "commit", "-qm", "synthetic simple retirement")
    before = module.git(repo, "worktree", "list", "--porcelain").stdout
    module.run_snapshot(repo, "simple", snapshot)
    assert module.git(repo, "worktree", "list", "--porcelain").stdout == before
    assert module.git(repo, "status", "--porcelain").stdout == b""
    def reject_reference(path: str, value: str) -> None:
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)
        module.git(repo, "add", "--", path)
        module.git(repo, "commit", "-qm", "synthetic dangling dependency")
        try:
            module.public_inventory(repo, snapshot, mode="simple")
        except ValueError as error:
            assert path in str(error), error
        else:
            raise AssertionError("retired dependency accepted")
        module.git(repo, "rm", "--", path)
        module.git(repo, "commit", "-qm", "synthetic dependency removed")
    reject_reference("scripts/consumer.py", "import obsolete_simple\n")
    reject_reference("ops/systemd/other.service", "Wants=obsolete-simple.service\n")
    reject_reference("tests/test-reader.py", "source = 'ops/systemd/obsolete-simple.service'\n")
    pinned = module.SIMPLE_CONTRACTS[0]
    (repo / pinned).write_text("{}\n")
    module.git(repo, "add", "--", pinned)
    module.git(repo, "commit", "-qm", "synthetic historical contract drift")
    try:
        module.public_inventory(repo, snapshot, mode="simple")
    except ValueError as error:
        assert "historical Weather contract drifted" in str(error)
    else:
        raise AssertionError("historical contract drift accepted")

print("Retired Weather snapshot runner and source inventory: PASS")
if (ROOT / ".git").exists():
    subprocess.run(["python3", str(ROOT / "scripts/retired-weather-source.py"), "audit"], check=True)
