#!/usr/bin/env python3
"""Preserve the retired WeatherNext bootstrap regression at its exact historical source."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL_SHA = "4e3e722c3b2a1d306ab96ea21aa3b8c3fc18cba8"

assert not (ROOT / "scripts/rpi5_weathernext_bootstrap.py").exists()
for relative in ("scripts/rpi5-deploy", "scripts/rpi5_deploy.py"):
    source = (ROOT / relative).read_text(encoding="utf-8")
    assert "weather-private-installer-bootstrap" not in source, relative
    assert "rpi5_weathernext_bootstrap" not in source, relative

# Keep the original synthetic security regression, including its original
# module and source assertions, isolated from the current backup engine.
with tempfile.TemporaryDirectory() as raw:
    checkout = Path(raw) / "historical"
    git = ["/usr/bin/git", "-C", str(ROOT)]
    subprocess.run(git + ["worktree", "add", "--detach", str(checkout), HISTORICAL_SHA], check=True)
    try:
        subprocess.run(
            [sys.executable, str(checkout / "tests/test-v12-weathernext-bootstrap.py")],
            cwd=checkout,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            check=True,
        )
    finally:
        subprocess.run(git + ["worktree", "remove", "--force", str(checkout)], check=True)
print("WeatherNext engine capability retired; historical regression: PASS")
