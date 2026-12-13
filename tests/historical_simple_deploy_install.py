"""Run retired SIMPLE-DEPLOY installer regressions only at their frozen source snapshot."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL_SHA = "c8d46a1e724c3dc3dceae8b8efcafb58dc9da02e"


def verify_retired_and_run(test_file: str, entrypoint: str, contract_path: str) -> None:
    assert not (ROOT / entrypoint).exists(), entrypoint
    contract = json.loads((ROOT / contract_path).read_text(encoding="utf-8"))
    assert contract["status"] == "RETIRED_HISTORICAL_ONLY_NO_INSTALLER"
    assert contract["retirement"] == {
        "issue": 1615,
        "historical_only": True,
        "current_installation_enabled": False,
        "historical_source_sha": HISTORICAL_SHA,
    }
    # Keep the original synthetic tests and their dependencies intact.
    # This isolated checkout is for CI only, not a host install or recovery.
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / "historical"
        git = ["/usr/bin/git", "-C", str(ROOT)]
        subprocess.run(
            git + ["worktree", "add", "--detach", str(checkout), HISTORICAL_SHA],
            check=True,
        )
        try:
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            subprocess.run(
                [sys.executable, str(checkout / "tests" / test_file)],
                cwd=checkout,
                env=env,
                check=True,
            )
        finally:
            subprocess.run(
                git + ["worktree", "remove", "--force", str(checkout)],
                check=True,
            )
