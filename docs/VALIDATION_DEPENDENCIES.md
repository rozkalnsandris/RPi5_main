# Local and CI validation dependencies

The full validation suite is still mandatory. The balcony regression group needs Jinja2 3.1.6, MarkupSafe 3.0.3, PyYAML 6.0.3 and websockets 16.0, plus the exact ARM64 wheel archives used by the existing HA launcher test.

Use the same explicit preparation command in CI and on RPi5. Supported environments are Linux CPython 3.11 ARM64 (RPi5) and 3.12 x86-64 (Ubuntu 24.04 CI). Python venv/ensurepip must already be available. The reviewed wheel URLs and SHA-256 values come from the corresponding PyPI release files (https://pypi.org/project/Jinja2/3.1.6/, https://pypi.org/project/MarkupSafe/3.0.3/, https://pypi.org/project/PyYAML/6.0.3/, https://pypi.org/project/websockets/16.0/) and the existing ha-admin-wheels.txt lock. The original HA runtime lock is unchanged.

As a normal user, after separate host provisioning authorization:

    python3 ./scripts/validation-dependencies.py prepare
    python3 ./scripts/validation-dependencies.py check
    make validate

Preparation creates only a new private validation directory outside the checkout, default ~/.rpi5-validation-v1 (CI uses RPI5_VALIDATION_ENV in its temporary directory). It provisions a venv, installs exact SHA-256-pinned wheels without an index, dependency resolution, source builds or global package installs, and downloads the exact four ARM64 wheel archives. CI therefore verifies the RPi5 wheel bytes too. A ready marker is written only after version, import-origin and wheel-integrity checks. A failed or existing directory is never overwritten, repaired or deleted automatically.

The full make test target checks the environment before running any regression group; the balcony runner checks it again and supplies the isolated interpreter and HA_ADMIN_WHEEL_DIR only to its test subprocesses. Validation itself never provisions dependencies. The existing synthetic child umask 0022 and restrictive checkout CI remain. All existing 332 commands remain, plus a dedicated dependency regression. No production Python, deployment permission, installer, HA runtime, or backup policy change.

An incomplete, stale or mismatched environment is a STOP. Any re-provisioning or cleanup on RPi5 requires a separate owner decision. Do not retry engine installation until the full local validation passes with the reviewed environment.
