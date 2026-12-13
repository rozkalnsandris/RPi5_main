#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts/targeted_legacy_regressions.py"
spec = importlib.util.spec_from_file_location("targeted_legacy_regressions", MODULE_PATH)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

assert module.normalize_base(None) is None
assert module.normalize_base("") is None
assert module.normalize_base("000000") is None
assert module.normalize_base("abc123") == "abc123"

assert module.select_groups(None) == (True, True)
assert module.select_groups(["README.md"]) == (False, False)
assert module.select_groups([".github/workflows/validate.yml"]) == (True, True)
assert module.select_groups(["scripts/run-validation-group.py"]) == (True, True)
assert module.select_groups(["scripts/targeted_legacy_regressions.py"]) == (True, True)
assert module.select_groups(["ops/lib/deploy_executor/example.py"]) == (True, True)
assert module.select_groups(["tests/hermes-deals-runner-smoke-example.py"]) == (True, False)
assert module.select_groups(["scripts/rpi5_deploy.py"]) == (False, True)
assert module.select_groups(["WeatherNext/example.py"]) == (False, True)
assert module.select_groups(["tests/test-WeAtHeRnExT-example.py"]) == (False, False)

# Execute both real runners under the restrictive RPi5 operator umask.
# The probe is synthetic and creates files only inside a temporary directory.
group_spec = importlib.util.spec_from_file_location(
    "validation_group", ROOT / "scripts/run-validation-group.py"
)
assert group_spec and group_spec.loader
group_runner = importlib.util.module_from_spec(group_spec)
group_spec.loader.exec_module(group_runner)

with tempfile.TemporaryDirectory() as raw:
    fixture_root = Path(raw)
    (fixture_root / "probe.py").write_text(
        "from pathlib import Path\n"
        "import stat\n"
        "import tempfile\n"
        "with tempfile.TemporaryDirectory(dir='.') as raw:\n"
        "    directory = Path(raw) / 'public'\n"
        "    directory.mkdir(mode=0o755)\n"
        "    assert stat.S_IMODE(directory.stat().st_mode) == 0o755\n"
        "    file = directory / 'fixture'\n"
        "    file.touch()\n"
        "    assert stat.S_IMODE(file.stat().st_mode) == 0o644\n",
        encoding="utf-8",
    )
    (fixture_root / "fail.py").write_text("raise SystemExit(7)\n", encoding="utf-8")
    manifest = fixture_root / "groups.json"
    manifest.write_text(json.dumps({
        "schema": group_runner.SCHEMA,
        "groups": {
            "probe": [[sys.executable, "./probe.py"]],
            "failure": [[sys.executable, "./fail.py"]],
        },
    }), encoding="utf-8")

    def run_group(name: str) -> int:
        with (
            mock.patch.object(group_runner, "ROOT", fixture_root),
            mock.patch.object(group_runner, "MANIFEST", manifest),
            mock.patch.object(sys, "argv", ["run-validation-group.py", name]),
        ):
            return group_runner.main()

    def expect_failure(operation) -> None:
        try:
            operation()
        except subprocess.CalledProcessError as error:
            assert error.returncode == 7
        else:
            raise AssertionError("runner accepted a failed test command")

    previous_umask = os.umask(0o077)
    try:
        assert run_group("probe") == 0
        assert os.umask(0o077) == 0o077
        expect_failure(lambda: run_group("failure"))
        assert os.umask(0o077) == 0o077
        with mock.patch.object(module, "ROOT", fixture_root):
            module.run_tests(("probe.py",))
            assert os.umask(0o077) == 0o077
            expect_failure(lambda: module.run_tests(("fail.py",)))
            assert os.umask(0o077) == 0o077
    finally:
        os.umask(previous_umask)

print("Targeted legacy regression selector: PASS")
print("Validation subprocess umask and failure propagation: PASS")
