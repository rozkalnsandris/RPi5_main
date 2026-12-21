import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/refresh-coloring-pages-replacement-participants-v1.py"
spec = importlib.util.spec_from_file_location("refresh_participants", MODULE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COUNTERPART = "2" * 40
WRITER = "7" * 64


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RefreshParticipantsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prefix = Path(self.tmp.name)
        self.template = json.loads((ROOT / mod.TEMPLATE_REL).read_text())

    def tearDown(self):
        self.tmp.cleanup()

    def provision(self):
        """Installed participants matching an old contract, except the
        admin binary which is already the new repo bytes."""
        contract = {"schema": self.template["schema"], "participants": {}}
        for name, spec_ in self.template["participants"].items():
            installed = {}
            for absolute in spec_["installed"]:
                destination = self.prefix / absolute.lstrip("/")
                destination.parent.mkdir(parents=True, exist_ok=True)
                if absolute in mod.REPO_INSTALLED:
                    raw = (ROOT / mod.REPO_INSTALLED[absolute]).read_bytes()
                    destination.write_bytes(raw)
                    installed[absolute] = "0" * 64  # stale pin
                elif absolute.endswith("coloring_pages_replacement_runtime_v2.py"):
                    raw = (
                        f"COUNTERPART_HEAD = '{COUNTERPART}'\n"
                        f"WRITER_SOURCE = '{WRITER}'\n"
                    ).encode()
                    destination.write_bytes(raw)
                    installed[absolute] = sha(raw)
                else:
                    raw = f"installed:{absolute}".encode()
                    destination.write_bytes(raw)
                    if absolute in (
                        "/usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core",
                        "/usr/local/sbin/rpi5-backup",
                    ):
                        destination.chmod(0o750)
                    installed[absolute] = sha(raw)
            contract["participants"][name] = {
                "status": spec_["status"],
                "installed": installed,
            }
        contract_path = self.prefix / mod.CONTRACT_REL
        contract_path.parent.mkdir(parents=True, exist_ok=True)
        contract_path.write_bytes(mod.canonical(contract))

        attestation = {
            "schema": "replacement-installed-coverage-v2",
            "scope": "ACTUAL_RPI5",
            "contract_sha256": sha(mod.canonical(contract)),
            "scheduler_inventory_sha256": "a" * 64,
            "direct_writer_exclusion_sha256": "b" * 64,
            "serialized_backup_restore_sha256": "d" * 64,
            "participants": {},
        }
        for name, spec_ in self.template["participants"].items():
            observed = {
                "status": spec_["status"],
                "source_identity_sha256": "e" * 64,
                "exclusion_or_guard_sha256": "f" * 64,
            }
            if name == "backup-and-restore":
                observed["private_file_fingerprints"] = {
                    "/usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core": [1, 2],
                    "/usr/local/sbin/rpi5-backup": [3, 4],
                }
            attestation["participants"][name] = observed
        attestation_path = self.prefix / mod.ATTESTATION_REL
        attestation_path.parent.mkdir(parents=True, exist_ok=True)
        attestation_path.write_bytes(mod.canonical(attestation))

        runtime = {
            "schema": "rozkalns.rpi5-main.coloring-pages-replacement-runtime.v2",
            "counterpart_head": COUNTERPART,
            "writer_sha256": WRITER,
            "image": "ghcr.io/rozkalnsandris/coloring-pages@sha256:" + "9" * 64,
            "pillow": "11.2.1",
            "browser_sha256": "8" * 64,
            "participant_contract_sha256": "0" * 64,
            "participant_evidence_sha256": "0" * 64,
        }
        (self.prefix / mod.RUNTIME_REL).write_bytes(mod.canonical(runtime))
        return contract

    def test_skip_when_not_provisioned(self):
        self.assertIn("SKIP_NOT_PROVISIONED", mod.refresh(ROOT, self.prefix))

    def test_partial_provisioning_fails(self):
        path = self.prefix / mod.RUNTIME_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"{}")
        with self.assertRaises(mod.RefreshError):
            mod.refresh(ROOT, self.prefix)

    def test_refresh_rebinds_admin_pin_only(self):
        self.provision()
        result = mod.refresh(ROOT, self.prefix)
        self.assertIn("REPLACEMENT_PARTICIPANT_REFRESH=PASS", result)

        contract_raw = (self.prefix / mod.CONTRACT_REL).read_bytes()
        contract = json.loads(contract_raw)
        self.assertEqual(contract_raw, mod.canonical(contract))
        admin_pin = contract["participants"]["admin"]["installed"][mod.ADMIN_BINARY]
        self.assertEqual(
            admin_pin, sha((ROOT / mod.ADMIN_SOURCE_REL).read_bytes())
        )
        for spec_ in contract["participants"].values():
            for absolute, digest in spec_["installed"].items():
                installed = self.prefix / absolute.lstrip("/")
                self.assertEqual(sha(installed.read_bytes()), digest, absolute)

        attestation_raw = (self.prefix / mod.ATTESTATION_REL).read_bytes()
        attestation = json.loads(attestation_raw)
        self.assertEqual(attestation["contract_sha256"], sha(contract_raw))
        self.assertEqual(attestation["scheduler_inventory_sha256"], "a" * 64)
        for name, spec_ in contract["participants"].items():
            observed = attestation["participants"][name]
            self.assertEqual(observed["exclusion_or_guard_sha256"], "f" * 64)
            self.assertEqual(
                observed["source_identity_sha256"],
                sha(mod.canonical(spec_["installed"])),
            )

        # Private fingerprints refreshed to actual metadata.
        fingerprints = attestation["participants"]["backup-and-restore"][
            "private_file_fingerprints"
        ]
        for absolute, pin in fingerprints.items():
            info = (self.prefix / absolute.lstrip("/")).lstat()
            self.assertEqual(pin[1], info.st_ino)
            self.assertEqual(pin[6], info.st_size)

        runtime = json.loads((self.prefix / mod.RUNTIME_REL).read_bytes())
        self.assertEqual(runtime["participant_contract_sha256"], sha(contract_raw))
        self.assertEqual(runtime["participant_evidence_sha256"], sha(attestation_raw))
        # Provisioned runtime identity untouched.
        self.assertEqual(runtime["counterpart_head"], COUNTERPART)
        self.assertEqual(runtime["writer_sha256"], WRITER)

    def test_library_drift_fails_unless_repin_allowed(self):
        self.provision()
        lib = (
            self.prefix
            / "usr/local/lib/coloring-pages-replacement"
            / "coloring_pages_replacement_execution_v1.py"
        )
        lib.write_bytes(b"tampered")
        with self.assertRaises(mod.RefreshError):
            mod.refresh(ROOT, self.prefix)
        result = mod.refresh(ROOT, self.prefix, allow_repin=True)
        self.assertIn("PASS", result)

    def test_private_backup_bytes_never_repinned(self):
        self.provision()
        core = (
            self.prefix
            / "usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core"
        )
        core.write_bytes(b"tampered-core")
        core.chmod(0o750)
        with self.assertRaises(mod.RefreshError):
            mod.refresh(ROOT, self.prefix, allow_repin=True)

    def test_runtime_incoherence_fails(self):
        self.provision()
        runtime_path = self.prefix / mod.RUNTIME_REL
        runtime = json.loads(runtime_path.read_bytes())
        runtime["counterpart_head"] = "3" * 40
        runtime_path.write_bytes(mod.canonical(runtime))
        with self.assertRaises(mod.RefreshError):
            mod.refresh(ROOT, self.prefix, allow_repin=True)

    def test_installer_and_deploy_wire_refresh_and_verify(self):
        installer = (ROOT / "scripts/install-coloring-pages-admin-publish-v1.sh").read_text()
        self.assertIn("refresh-coloring-pages-replacement-participants-v1.py", installer)
        self.assertNotIn("--allow-participant-repin", installer)
        self.assertIn("REPLACEMENT_NOT_ENABLED", installer)
        deploy = (ROOT / "scripts/deploy-ausmalwiese-admin-v1.py").read_text()
        self.assertIn("replacement_enabled", deploy)
        self.assertIn("REPLACEMENT_PARTICIPANT_REFRESH_FAILED", deploy)


if __name__ == "__main__":
    unittest.main()
