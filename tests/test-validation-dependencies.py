#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("validation_dependencies", ROOT / "scripts/validation-dependencies.py")
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

runner_spec = importlib.util.spec_from_file_location("validation_group", ROOT / "scripts/run-validation-group.py")
assert runner_spec and runner_spec.loader
runner = importlib.util.module_from_spec(runner_spec)
runner_spec.loader.exec_module(runner)


class ValidationDependenciesTests(unittest.TestCase):
    def test_platform_locks_and_fixture_inventory(self):
        for version, machine, lock in (((3, 11), "aarch64", module.ARM), ((3, 12), "x86_64", module.X86)):
            with mock.patch.object(module.sys, "version_info", version), mock.patch.object(module.platform, "machine", return_value=machine):
                self.assertEqual(module.native_lock(), lock)
        with mock.patch.object(module.sys, "version_info", (3, 13)):
            with self.assertRaises(ValueError):
                module.native_lock()
        self.assertEqual(len(module.wheel_hashes()), 4)
        self.assertEqual(len(module.lock_digest()), 64)

    def test_fixture_integrity_and_exact_inventory(self):
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw)
            sample = b"synthetic wheel bytes"
            wheel = path / "fixture.whl"
            wheel.write_bytes(sample)
            wheel.chmod(0o600)
            with mock.patch.object(module, "wheel_hashes", return_value={wheel.name: hashlib.sha256(sample).hexdigest()}):
                module.verify_wheels(path)
                wheel.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    module.verify_wheels(path)
                wheel.write_bytes(sample)
                (path / "unexpected.whl").touch()
                with self.assertRaisesRegex(ValueError, "inventory"):
                    module.verify_wheels(path)

    def test_prepare_is_explicit_and_check_is_read_only(self):
        with tempfile.TemporaryDirectory() as raw, \
                mock.patch.object(module.os, "geteuid", return_value=1000), \
                mock.patch.object(module, "native_lock", return_value=module.ARM), \
                mock.patch.object(module, "verify_environment", return_value={"python": "synthetic", "wheel_dir": "synthetic"}) as verify, \
                mock.patch.object(module.subprocess, "run") as run:
            path = Path(raw) / "validation"
            with self.assertRaises(FileNotFoundError):
                module.check(path)
            self.assertFalse(path.exists())
            run.assert_not_called()
            verify.assert_not_called()
            module.prepare(path)
            self.assertEqual(run.call_count, 3)
            self.assertIn("venv", run.call_args_list[0].args[0])
            for call in run.call_args_list[1:]:
                for option in ("--require-hashes", "--no-index", "--no-cache-dir", "--no-deps", "--only-binary=:all:", "--isolated"):
                    self.assertIn(option, call.args[0])
                self.assertTrue(call.kwargs["check"])
                self.assertEqual(call.kwargs["umask"], 0o077)
            self.assertIn(str(module.ARM), run.call_args_list[2].args[0])
            self.assertIn("manylinux2014_aarch64", run.call_args_list[2].args[0])
            self.assertEqual((path / "ready").read_text(), module.lock_digest() + "\n")
            run.reset_mock()
            self.assertEqual(module.check(path), {"python": "synthetic", "wheel_dir": "synthetic"})
            with self.assertRaises(FileExistsError):
                module.prepare(path)
            run.assert_not_called()
            (path / "ready").write_text("stale\n")
            with self.assertRaisesRegex(ValueError, "lock changed"):
                module.check(path)
            run.assert_not_called()

    def test_failed_prepare_never_marks_ready_or_retries(self):
        with tempfile.TemporaryDirectory() as raw, \
                mock.patch.object(module.os, "geteuid", return_value=1000), \
                mock.patch.object(module, "native_lock", return_value=module.ARM), \
                mock.patch.object(module.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "synthetic")) as run:
            path = Path(raw) / "validation"
            with self.assertRaises(subprocess.CalledProcessError):
                module.prepare(path)
            self.assertTrue(path.is_dir())
            self.assertFalse((path / "ready").exists())
            with self.assertRaises(FileNotFoundError):
                module.check(path)
            with self.assertRaises(FileExistsError):
                module.prepare(path)
            self.assertEqual(run.call_count, 1)

    def test_only_balcony_receives_isolated_environment(self):
        groups = {"balcony": [["python3", "./synthetic.py"]], "misc": [["python3", "./synthetic.py"]]}
        receipt = json.dumps({"python": "/synthetic/venv/bin/python3", "wheel_dir": "/synthetic/arm64-wheels"})
        with mock.patch.object(runner, "load_groups", return_value=groups), \
                mock.patch.object(runner.subprocess, "check_output", return_value=receipt) as check, \
                mock.patch.object(runner.subprocess, "run") as run, \
                mock.patch.dict(os.environ, {"PATH": "/usr/bin", "PYTHONPATH": "synthetic", "PYTHONHOME": "synthetic"}):
            with mock.patch.object(sys, "argv", ["runner", "balcony"]):
                self.assertEqual(runner.main(), 0)
            self.assertEqual(check.call_count, 1)
            self.assertEqual(check.call_args.args[0][-1], "check")
            child = run.call_args.kwargs["env"]
            self.assertEqual(child["PATH"], "/synthetic/venv/bin:/usr/bin")
            self.assertEqual(child["HA_ADMIN_WHEEL_DIR"], "/synthetic/arm64-wheels")
            self.assertNotIn("PYTHONPATH", child)
            self.assertNotIn("PYTHONHOME", child)
            self.assertEqual(run.call_args.kwargs["umask"], 0o022)
            self.assertEqual(os.environ["PATH"], "/usr/bin")
            check.reset_mock()
            run.reset_mock()
            with mock.patch.object(sys, "argv", ["runner", "misc"]):
                self.assertEqual(runner.main(), 0)
            check.assert_not_called()
            self.assertIsNone(run.call_args.kwargs["env"])
            run.reset_mock()
            check.side_effect = subprocess.CalledProcessError(1, "synthetic")
            with mock.patch.object(sys, "argv", ["runner", "balcony"]):
                with self.assertRaises(subprocess.CalledProcessError):
                    runner.main()
            run.assert_not_called()

    def test_root_and_checkout_locations_are_refused(self):
        with mock.patch.object(module.os, "geteuid", return_value=0):
            with self.assertRaisesRegex(ValueError, "normal user"):
                module.check_location(Path("/unused"))
        with mock.patch.object(module.os, "geteuid", return_value=1000):
            with self.assertRaisesRegex(ValueError, "outside the checkout"):
                module.check_location(ROOT / "validation")


if __name__ == "__main__":
    unittest.main()
