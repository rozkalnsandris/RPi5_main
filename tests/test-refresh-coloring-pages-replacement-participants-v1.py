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


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RefreshParticipantsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prefix = Path(self.tmp.name)
        self.template = json.loads((ROOT / mod.TEMPLATE_REL).read_text())
        self.mapping = json.loads((ROOT / mod.MAPPING_REL).read_text())

    def tearDown(self):
        self.tmp.cleanup()

    def provision(self, private_pin="c" * 64):
        # Old installed contract: stale admin pin, private core pin present.
        old = json.loads(json.dumps(self.template))
        for spec_ in old["participants"].values():
            for path, digest in spec_["installed"].items():
                if digest is None:
                    spec_["installed"][path] = private_pin
        old["participants"]["admin"]["installed"][
            "/usr/local/bin/coloring-pages-admin-publish"
        ] = "0" * 64
        contract_path = self.prefix / mod.CONTRACT_REL
        contract_path.parent.mkdir(parents=True, exist_ok=True)
        contract_path.write_bytes(mod.canonical(old))

        attestation = {
            "schema": "replacement-installed-coverage-v2",
            "scope": "ACTUAL_RPI5",
            "contract_sha256": sha(mod.canonical(old)),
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
            "participant_contract_sha256": "0" * 64,
            "participant_evidence_sha256": "0" * 64,
        }
        (self.prefix / mod.RUNTIME_REL).write_bytes(mod.canonical(runtime))

        # Private backup core bytes matching the carried-over pin.
        core = self.prefix / "usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core"
        core.parent.mkdir(parents=True, exist_ok=True)
        core.write_bytes(b"private-core")
        return sha(b"private-core")

    def test_skip_when_not_provisioned(self):
        result = mod.refresh(ROOT, self.prefix)
        self.assertIn("SKIP_NOT_PROVISIONED", result)

    def test_partial_provisioning_fails(self):
        path = self.prefix / mod.RUNTIME_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"{}")
        with self.assertRaises(mod.RefreshError):
            mod.refresh(ROOT, self.prefix)

    def test_refresh_installs_sources_and_rebinds_pins(self):
        private_pin = self.provision()
        # Re-provision with the real private pin.
        old = json.loads((self.prefix / mod.CONTRACT_REL).read_bytes())
        old["participants"]["backup-and-restore"]["installed"][
            "/usr/local/lib/rpi5-maintenance/rpi5-backup-v10-core"
        ] = private_pin
        (self.prefix / mod.CONTRACT_REL).write_bytes(mod.canonical(old))

        result = mod.refresh(ROOT, self.prefix)
        self.assertIn("REPLACEMENT_PARTICIPANT_REFRESH=PASS", result)

        contract_raw = (self.prefix / mod.CONTRACT_REL).read_bytes()
        contract = json.loads(contract_raw)
        self.assertEqual(contract_raw, mod.canonical(contract))
        # Every installed participant file matches the contract.
        for spec_ in contract["participants"].values():
            for absolute, digest in spec_["installed"].items():
                installed = self.prefix / absolute.lstrip("/")
                self.assertEqual(sha(installed.read_bytes()), digest, absolute)
        # Admin binary is the current repo bytes, executable.
        admin = self.prefix / "usr/local/bin/coloring-pages-admin-publish"
        self.assertEqual(
            admin.read_bytes(),
            (ROOT / "ops/bin/coloring-pages-admin-publish").read_bytes(),
        )
        self.assertTrue(admin.stat().st_mode & 0o111)

        attestation_raw = (self.prefix / mod.ATTESTATION_REL).read_bytes()
        attestation = json.loads(attestation_raw)
        self.assertEqual(attestation["contract_sha256"], sha(contract_raw))
        # Reviewed evidence preserved, identities recomputed.
        self.assertEqual(attestation["scheduler_inventory_sha256"], "a" * 64)
        for name, spec_ in contract["participants"].items():
            observed = attestation["participants"][name]
            self.assertEqual(observed["exclusion_or_guard_sha256"], "f" * 64)
            self.assertEqual(
                observed["source_identity_sha256"],
                sha(mod.canonical(spec_["installed"])),
            )
        self.assertIn(
            "private_file_fingerprints",
            attestation["participants"]["backup-and-restore"],
        )

        runtime = json.loads((self.prefix / mod.RUNTIME_REL).read_bytes())
        self.assertEqual(runtime["participant_contract_sha256"], sha(contract_raw))
        self.assertEqual(runtime["participant_evidence_sha256"], sha(attestation_raw))

    def test_installer_and_deploy_wire_refresh_and_verify(self):
        installer = (ROOT / "scripts/install-coloring-pages-admin-publish-v1.sh").read_text()
        self.assertIn("refresh-coloring-pages-replacement-participants-v1.py", installer)
        self.assertIn("REPLACEMENT_NOT_ENABLED", installer)
        self.assertLess(
            installer.index('install -o root -g root -m 0755 "$REPO/ops/bin/coloring-pages-admin-publish"'),
            installer.index("refresh-coloring-pages-replacement-participants-v1.py"),
        )
        deploy = (ROOT / "scripts/deploy-ausmalwiese-admin-v1.py").read_text()
        self.assertIn("replacement_enabled", deploy)
        self.assertIn("REPLACEMENT_PARTICIPANT_REFRESH_FAILED", deploy)


if __name__ == "__main__":
    unittest.main()
