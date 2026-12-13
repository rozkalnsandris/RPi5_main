#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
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
    module.git(repo, "config", "user.email", "synthetic@example.invalid")
    files = {
        "ops/weather.py": "pass\n",
        "scripts/consumer.py": "# WEATHERNEXT\n",
        "scripts/.env": "weather\n",
        "evidence/example.txt": "weather\n",
        "scripts/run-validation-group.py": "import sys; assert sys.argv[1:] == ['weather']\n",
        "scripts/targeted_legacy_regressions.py": "import os; assert 'VALIDATE_BASE' not in os.environ\n",
    }
    for name, source in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    module.git(repo, "add", "--", *files)
    module.git(repo, "commit", "-qm", "synthetic historical snapshot")
    snapshot = module.git(repo, "rev-parse", "HEAD").stdout.decode().strip()
    named, refs = module.inventory(repo, snapshot)
    assert named == ["ops/weather.py"], named
    assert refs == ["scripts/consumer.py", "scripts/run-validation-group.py"], refs
    (repo / "scripts/run-validation-group.py").write_text("raise SystemExit(7)\n")
    module.git(repo, "add", "--", "scripts/run-validation-group.py")
    module.git(repo, "commit", "-qm", "synthetic successor")
    before = module.git(repo, "worktree", "list", "--porcelain").stdout
    previous_umask = os.umask(0o077)
    try:
        module.run_snapshot(repo, "group", snapshot)
        module.run_snapshot(repo, "legacy", snapshot)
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

print("Retired Weather snapshot runner and source inventory: PASS")
if (ROOT / ".git").exists():
    subprocess.run(["python3", str(ROOT / "scripts/retired-weather-source.py"), "audit"], check=True)
