#!/usr/bin/env python3
from pathlib import Path

from historical_simple_deploy_install import verify_retired_and_run


if __name__ == "__main__":
    verify_retired_and_run(
        Path(__file__).name,
        "scripts/reconcile-simple-deploy-weather-data-v1.py",
        "ops/deploy/simple-deploy-weather-data-v1.json",
    )
