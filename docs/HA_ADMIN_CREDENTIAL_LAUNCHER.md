# HA credential custody and one-shot RDC launcher (#1569)

**Source only.** No installation, HA user/token, sudoers change, host-key generation, transient unit or actual API request is authorized by this source outcome. The existing #1568 transport and dry-run source are unchanged. This first deployed capability, if separately authorized, is one authenticated **read-only probe**, not permission to run watering or make arbitrary HA changes.

## Fixed architecture

The root-owned launcher verifies an independently owner-approved release manifest and root-owned one-shot permit, consumes a durable exclusive marker **before** dispatch, and starts only the fixed transient `rpi5-ha-admin-probe.service`. The unprivileged dynamic identity receives one purpose-specific encrypted systemd credential. The worker verifies the release again, imports the two exact pinned wheels directly as archives under isolated Python, verifies the existing client's probe-plan binding, transfers the credential through an anonymous pipe on FD 3 and uses the existing HA transport. No new daemon, listener, global pip install, browser session extraction, plaintext credential file, token in arguments/environment or generic root/API shell. The root launcher never opens the credential; only the separately authorized unit worker receives plaintext inside the runtime boundary. Stdout is restricted to validated version/boolean or a fixed failure status; raw response/error output is not forwarded.

Use systemd 252, CPython 3.11 on aarch64 and the fixed local HA origin. The current isolated Python on RPi5 lacks websockets; the package uses two independently hash-pinned wheels instead of creating a mutable venv or upgrading system Python. PyYAML uses its pure-Python fallback when imported from the archive. Root and the trusted operating-system package/runtime base, including systemd, Python, the kernel and their configuration, are part of the trust boundary. This does not isolate a credential from a compromised root account, unrestricted sudo/Docker access, or a malicious trusted dependency. No claim is made that BPF, cgroup or namespace restrictions are effective on this host until the separate no-secret preflight proves them. IP filtering is defense in depth; the reviewed client itself binds the origin and port.

## Exact release preparation and installation boundary

Prepare the package **off-host from the exact approved merged Git revision**; verify the Git source/blob identity independently before creating the release manifest. Download the exact wheel files in `ops/requirements/ha-admin-wheels.txt`, checking the published SHA-256 values. Example offline-staging download (no runtime install):

```bash
python3 -m pip download --disable-pip-version-check --require-hashes --no-deps --only-binary=:all: --platform manylinux2014_aarch64 --python-version 3.11 --implementation cp --abi cp311 --dest wheels -r ops/requirements/ha-admin-wheels.txt
```

Install only the following independently verified files under `/usr/local/libexec/rpi5-ha-admin/` (directories root:root 0755, regular files root:root 0644 except launcher 0755, no symlinks, writable parents or multiple hardlinks):

- `ops/lib/ha_admin_launcher.py`, `ops/lib/ha_admin_api.py`, `ops/homeassistant/balkons-watering-dry-run.yaml`.
- The two exact wheel filenames under `wheels/` from the lock file.
- `release.json` containing exactly `source` (full approved Git SHA) and `files` (mapping of those five relative paths to their independently verified SHA-256 digests). Do not calculate a new trusted baseline from an unverified installed checkout. Manifest hash and release SHA are part of the owner authorization receipt.

Separate root-private state directory: `/var/lib/rpi5-ha-admin`, root:root 0700. Future exact owner installation authorization must bind source and artifact hashes, root-owned destination, creation-only/no-overwrite conditions, dependency archives, and state directory. No in-place updates or system package changes. Root must verify the installed launcher before granting any execution permission; its own self-check cannot make the already-running interpreter trustworthy. The system interpreter must be the approved distribution binary at `/usr/bin/python3.11`. Do not authorize a caller-controlled checkout or interpreter. There is no generic sudoers entry in this PR. If needed, separately approve only the literal root-owned launcher with exact `check` or `probe` argument, no wildcards, no SETENV and no general systemd-run or Python delegation. Root-only permit creation and credential custody must not be delegated. Do not claim privilege separation if the RDC identity already has unrestricted root-equivalent access.

RPi5 read-only preflight observed the root-owned `/usr/bin/systemd` symlink resolving to the protected regular executable `/usr/lib/systemd/systemd`. The launcher uses only that fixed canonical path for both strict ancestry/file validation and the systemd 252 version command. It does not follow the alias, accept arbitrary symlinks or relax checks for any artifact, parent or credential. This is the observed Debian merged-/usr host layout, not a generic portability guarantee. See [Debian 12 ARM64 release notes](https://www.debian.org/releases/bookworm/arm64/release-notes/ch-information.en.html) and [Python 3.11 pathlib lstat](https://docs.python.org/3.11/library/pathlib.html#pathlib.Path.lstat).

The installed launcher's `check` subcommand is metadata-only: verify fixed host, Python/systemd version, cgroup v2 availability, absence of the static dynamic-user/group name, trusted file ancestry and exact manifest, and credential presence/mode/size only. It never authenticates, decrypts or reads ciphertext. Independently validate the transient unit's actual sandbox (no credential, synthetic worker, separate approved test): non-root distinct UID, no effective capabilities, no core dump, read-only protected filesystem/home denial, actual address-family and cgroup IP restrictions, bounded start/runtime/stop, no restart and fixed unit name unused. Use a controlled isolated test setup to verify network denial without sending traffic to production or external destinations. A cgroup v2 file or systemd directive alone does not establish BPF enforcement. Verify HA local origin and absence of unexpected local listener substitution. If any capability or ownership check is missing, block before token provisioning. Do not weaken the sandbox to get a successful test.

## Owner-only credential provisioning (never through RDC/chat)

In an independently trusted authenticated HA session, create a dedicated **non-owner administrator** identity and one individually revocable long-lived access token. Do not extract/reuse another account's token, browse protected storage, or print an existing token. Use an owner-controlled private non-recorded terminal on RPi5 (for example the owner's own SSH session); never submit the token to ChatGPT, RDC, command arguments, shell history, screenshots, logs or automated clipboard access. If that private terminal is unavailable, do not create the token yet. The owner must retain independent HA access to revoke the token. Full administrator privilege is inherently broad; the launcher is not a HA permission-reduction mechanism.

Reuse the systemd credential convention from #192. Ciphertext only: `/etc/credstore.encrypted/ha-admin-api`, root:root 0600, regular single-link file with protected root-owned ancestry. Before the first mutation confirm the intended target is absent (including symlinks) and the existing host encryption key is present with root-only metadata at `/var/lib/systemd/credential.secret`; do not open, hash or copy it. Missing host key requires separate explicitly authorized setup, not implicit generation by encrypt. The following **owner-only** root-terminal recipe assumes those checks, exact approval, and an existing protected credential directory; do not run it in RDC, a logged terminal, CI or an agent shell:

```bash
set +x
set -o pipefail
set -o noclobber
umask 077
unset CREDENTIALS_DIRECTORY
test -t 0 && test -t 2 &&
test -f /var/lib/systemd/credential.secret &&
test ! -L /var/lib/systemd/credential.secret &&
test ! -e /etc/credstore.encrypted/ha-admin-api &&
test ! -L /etc/credstore.encrypted/ha-admin-api &&
/usr/bin/systemd-ask-password --echo=no -n --timeout=90 'HA access credential' |
  /usr/bin/systemd-creds encrypt --with-key=host --name=ha-admin-api - - > /etc/credstore.encrypted/ha-admin-api
```

Owner verifies pipeline success and encrypted-file metadata, not content. Any failure/ambiguity consumes the attempt; an empty/partial ciphertext target may remain: do not retry, overwrite or clean up without a new exact recovery decision. The encrypted object is named and host-bound; it is not portable. The secret never becomes an argv value or a plaintext disk file. No routine decrypt/show operation. Host-key rotation and token revocation are independent owner operations; never remove existing credentials or share the new token. This recipe requires the owner to ensure root-only key/parent metadata and no terminal recording before typing.

## One authenticated read-only probe

After separate installation and credential authority, run the exact installed launcher `check` and compare the reported source, manifest digest and probe plan with the independent approved release. Do not confuse metadata PASS with authentication. The owner authorizes **one** `probe` via root-only `/var/lib/rpi5-ha-admin/probe.json` (regular file mode 0600, exclusive creation). Exact JSON fields:

- `source`, `manifest_sha256`, `plan_sha256`: the independently approved values, matching check.
- `operation`: `probe`; `target`: `127.0.0.1:8123`.
- `expires_unix`: integer UTC epoch within 15 minutes; `sandbox_preflight_pass`: true only after actual verified no-secret preflight.

The root owner, not the RDC caller, creates this permit after exact authorization. A caller-generated plan digest is not authority. Require `probe.consumed` absent before arming. Invoke exactly `/usr/local/libexec/rpi5-ha-admin/ops/lib/ha_admin_launcher.py probe` using the separately authorized execution identity. The fixed consumed file is created exclusively and fsynced before dispatch. It is not deleted automatically, even on timeout or success. Concurrent/repeated invocation cannot replay the permit. A future owner-authorized recovery or fresh probe must explicitly reconcile the consumed marker and previous outcome, never silently rearm. The transient unit has no automatic restart and bounded service time; a timeout of the systemd-run client does not prove that the server-side unit or request was cancelled. No implicit stop/cleanup/retry. Confirm the result is only version and true, indicating REST health and HA's non-owner admin classification from the existing client. The exact dedicated account is bound through the owner's separate token provisioning, not independently established by the boolean response. No HA write or actuator safety proof.

This initial registry deliberately accepts only `probe`. New administrative operations use the same launcher/transport with a separately reviewed exact operation registration, source/target/payload and pre/postconditions, correct version-specific API binding, risk classification and one-shot permit/consumption design. Never authorize by changing only caller arguments, permit JSON, or a plan hash; the reviewed code must recognize the operation. Writes must have exact LIVE authority and separate dispatch/recovery semantics. No #1566 inhibit release, watering or arbitrary service command.

## Offline evidence and documentation

The focused tests exercise the exact source's permit/hash binding, public artifact digests, ownership/type ancestry, pipe, fixed sandbox properties, unknown request refusal, output projection and fail-closed one-shot dispatch using synthetic inputs only. CI also verifies the pinned wheel archive imports and compatibility with the merged client plan. Actual systemd/ARM64/kernel sandbox behavior, credential delivery, HA version and authentication require separately authorized host evidence. The two archive hashes are published by PyPI for the exact filenames; no claim that an actual host import has been performed.

References: [systemd 252 systemd-creds](https://manpages.debian.org/bookworm/systemd/systemd-creds.1.en.html), [systemd.exec](https://manpages.debian.org/bookworm/systemd/systemd.exec.5.en.html), [systemd-run](https://manpages.debian.org/bookworm/systemd/systemd-run.1.en.html), [systemd-ask-password](https://manpages.debian.org/bookworm/systemd/systemd-ask-password.1.en.html), [HA authentication](https://developers.home-assistant.io/docs/auth_api/), [websockets 16.0 release](https://pypi.org/project/websockets/16.0/), [PyYAML 6.0.3 release](https://pypi.org/project/PyYAML/6.0.3/).

No source merge authorizes installation, token creation, permission changes or live execution.
