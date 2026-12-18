# Coordinated production replacement v2

Tracking #1657 and rozkalnsandris/coloring-pages#676; application counterpart
[PR #678](https://github.com/rozkalnsandris/coloring-pages/pull/678) at exact head
`64076e50b97d6f14075fedcd9295da759c838d90`. RPi baseline
`271eff38e3e1b891502817d1c66c91ec4a7ee17c`. Both source PRs are one coordinated
candidate. Do not merge either independently or regard source acceptance as
production enablement.

## Source integration

The protected ADMIN confirmation path uses the existing composable v2
coordinator, not the fixture adapter or a direct call to the writer core.
The production branch reads the user's exact already accepted request and
prepared PNG, independently rechecks manifest, old slot, registries and unique
history tip, reserves the existing publication inode, creates sealed dispatch
evidence, runs the pinned worker, checks the exact catalogue delta and
immutable bytes, generates/verifies sitemap and actual public consumers,
seals the real ADMIN terminal receipt and prospective release, advances the
external checkpoint, and only then releases the durable reservation. Failure
after any intent leaves unresolved state. No retry, rollback or cleanup
path. Fixture entry points retain their separate temporary-root gate. Revised
or missing-history archive targets remain blocked; ordinary unrelated legacy
lifecycle retains its previous path when the reviewed runtime is active.

The production verifier bounds replacement-owned retained evidence (256 MiB /
4096 entries); independent writer history validation retains its own existing
limits. It does not scan/load the entire public corpus for every request.
Exact-history or resource bound exhaustion blocks. No automatic pruning.

The runtime pin `/etc/coloring-pages-replacement/runtime-v2.json` is canonical
JSON, root-owned mode 0644. Exact keys:
`schema`, `counterpart_head`, `writer_sha256`, `image`, `pillow`,
`participant_contract_sha256`, `participant_evidence_sha256`, `browser_sha256`.
Use the reviewed immutable GHCR digest (linux/arm64), source aggregate,
actual pinned Pillow and root-controlled executable SHA-256 for the
already provisioned Playwright 1.64.0 regular Chromium. Both preflight and
actual capture revalidate the executable and pass its resolved path explicitly
to launch; implicit headless-shell selection is forbidden. No image pull, browser install,
host Pillow install, configurable content root or network access inside the
worker. Preflight exact writer/container lock identity and browser
capability before ADMIN mutation and dispatch. Public evidence uses bounded
GET-only same-origin retrieval of exact catalogue/sitemap/media, actual
desktop/mobile detail selector, complete print raster comparison and actual
ZIP byte/order validation. A visible gallery card must match; pagination
does not bypass the separately verified catalogue alias and thumb bytes.
No physical print, external analytics request, or user browser access.

Host/container independently verify and acquire the existing same inode with
the same operator UID/GID. The host checks durable DISPATCH_INTENT and the
external prefix, releases its lock, and the worker independently reacquires.
A successful Docker exit alone is insufficient without separate absence of
the exact token-named container. Uncertain exit leaves the reservation
unresolved; no kill/relaunch.

The external checkpoint is
`/var/lib/coloring-pages-replacement/checkpoint.json`, in a pre-provisioned
0700 operator directory under a root-owned parent. It has no initializer or
repair path. Persist the exact prospective prefix/terminal identity before
removing the active barrier. Empty initialization requires separate reviewed
evidence that every retained root is empty. Source release alone does not
initialize or enable anything.

### ADMIN service namespace and browser provisioning

The source-owned `ops/systemd/coloring-pages-admin-publish.service` keeps
`ProtectSystem=strict`, `ProtectHome=true`, the existing unprivileged user and
other hardening. The only extra write exception is
`-/var/lib/coloring-pages-replacement` (optional until provisioned); do not
allow all of `/var/lib` or relax the sandbox. The existing content path remains
the other write exception. A source-only/disabled installation can still
start without any replacement directory or browser package. A loader regression
exercises the actual ADMIN module's fixed-path import with and without a
provisioned runtime pin, independently of the disposable backend constructor.

The ADMIN interpreter is explicitly `/usr/bin/python3 -I`. Later, separately
authorized provisioning must install only Playwright 1.64.0 and its reviewed
dependencies for that interpreter into the real, root-controlled
`/usr/local/lib/coloring-pages-replacement/browser-python` target directory,
not the user site, home cache, mutable checkout or a second ADMIN service.
The installed unit fixes `PLAYWRIGHT_BROWSERS_PATH` to
`/usr/local/share/coloring-pages-replacement/browser`. Provision the compatible
regular Chromium there through the reviewed Playwright distribution, verify
root control (including package/dependency/browser tree and ancestors), exact
package version, executable identity and system libraries, and set the
actual browser SHA-256 in the owner-reviewed runtime pin. These are source
installation requirements, not commands executed by ADMIN; no browser,
system package or host Pillow installation takes place during a request.
Only the production replacement probe adds the fixed package path after
checking the isolated interpreter and root-controlled directories. It checks
the imported package and distribution location/version before browser
launch, rejects executable paths outside the fixed browser store, and
launches the exact hash-verified executable both before dispatch and during
capture. The production Chromium child uses the service's private temporary
directory as HOME, without inheriting the ADMIN service environment or opening
a user browser profile. Ordinary disabled startup does not import Playwright.

Checkpoint reads additionally require a writable effective service mount
for the directory and file and operator write/search access. This check is
read-only and is repeated under the publication lock before reservation and
dispatch. A readable but read-only checkpoint cannot admit a replacement.
The disposable systemd CI regression exercises both the previous restricted
namespace and the corrected exact-directory exception, with an atomic rename
probe on disposable storage, denial outside the allowlist, and startup with
an absent optional checkpoint directory. A separate disposable CI namespace
uses the same system interpreter, real pinned Playwright and a root-owned
copy of the reviewed regular Chromium to exercise production browser
admission and launch without home access. It does not initialize, write, or
inspect an installed RPi5 configuration. Actual service namespace and browser
capability remain required at the owner-gated rollout.

## Participants and serialized backup

The existing standalone Drive ingest, sitemap publisher/gate and catalogue
hide operators now invoke the same reviewed reservation guard on their held
publication lock, as do the existing ADMIN/metadata operators. Historical
fixture tests still pin the exact source identities; deliberate changes
update the pins rather than remove assertions. The immutable shared
reservation/publication bytes used in the worker are unchanged.

`ops/contracts/coloring-pages-replacement-participants-v2.json` defines the
complete named source identity contract and exact root-controlled installed
paths; the source mapping in
`tests/fixtures/coloring-pages-replacement-participant-paths-v2.json` is
independently checked by CI. The root-owned installed contract is
`/usr/local/lib/coloring-pages-replacement/participants-v2.json`.
Installation of those bytes is **not** authorized by this source PR.

The separately reviewed ACTUAL_RPI5 attestation at
`/etc/coloring-pages-replacement/participants-v2.json` must bind that exact
contract, actual source identities, all actual scheduler/writer reachability
and exclusion/guard evidence, and serialized backup/restore acceptance.
Required keys: schema `replacement-installed-coverage-v2`, scope
`ACTUAL_RPI5`, contract_sha256, scheduler_inventory_sha256,
direct_writer_exclusion_sha256, serialized_backup_restore_sha256, and
participants (exact named set, each with status, source_identity_sha256,
exclusion_or_guard_sha256). The application independently hashes each
installed root-controlled source and checks the direct host importer is
absent or root-owned non-executable. Root-controlled attestation is an
operator trust decision, not a way to infer unknown schedule coverage or to
self-authorize installed drift. Old uncontrolled copies/direct/scheduled
writers must be excluded at the later LIVE gate. Ordinary authorized
container import remains new-ID-only. Arbitrary owner/root Docker access is
outside the application trust boundary.

The existing serialized encrypted backup wrapper passes its inherited
maintenance descriptor to the existing backup core. After its backup lock,
the core calls the fixed root-owned hook for an explicitly provisioned
runtime. The hook proves both inherited lock inodes and flock holders,
takes the existing publication lock once, blocks an active reservation,
streams complete content/state/external checkpoint inventory (bytes, modes,
numeric owners, xattrs; no symlinks, hardlinks or cross-filesystem traversal),
independently validates terminal checkpoint history and staged rsync copy,
then allows the core's existing tar/age/transport/retention pipeline to
continue. It does not start a parallel backup system. Offline
`verify-restored` independently checks an extracted disposable payload; it
never applies a restore. Initial backup validation may be run against the
separately provisioned config/checkpoint while ADMIN still lacks the required
installed coverage attestation. No actual host backup or restore in this PR.

## Acceptance and rollout boundary

CI preserves #1653/#1655 historical fixture acceptance and adds actual
candidate worker + production coordinator on a disposable root. The real ADMIN
HTTP handler serves the unchanged checked-in UI on loopback; actual denied
marker/Origin/Fetch Metadata/CSRF/stale/changed-confirmation requests and two
successful revisions plus NO_CHANGE are exercised. The browser test drives
catalogue/edit/upload/preview/confirm at 1440 and 412 pixels. The exact
print-master tool runs in a disposable subprocess with umask 0022, representing
the container output mode independently of the ADMIN service's umask. The
newly prepared single-link, owner-controlled regular file is tightened
from 0644 to 0600 by its descriptor before validation; unsafe metadata,
links, byte drift or a looser mode at confirmation block. Both participant
source pins bind this exact ADMIN change.
Actual public loopback desktop/mobile detail, ordered print canvas and ZIP
remain verified. Chromium's native print compositor writes a disposable PDF
and checks its A4 page sizes, count and ordered artwork ink using Poppler.
Independent checkpoints, offline restore and isolated root CI with real
flock/rsync/tar/age/decrypt/restore remain required. The loopback marker
checks cover the application's trusted-proxy boundary, not the installed
Cloudflare Access identity provider. The isolated image transport and root
attestation substitutes never satisfy the production installed coverage
attestation. No physical printer, deployed HTTP or actual RPi5 installation
is exercised by source QA.

Before a single owner rollout gate, independently prove exact installed
ARM image digest and Pillow, root-controlled Chromium capability and
available resources, participant/scheduler coverage and direct exclusion,
actual installed operator identity and same-inode lock, empty initial
retained roots or reviewed existing checkpoint, and real serialized
encrypted backup/restore capability. Only then install and enable the exact
reviewed runtime under a separate owner authorization; no real activity
replacement until its own exact confirmation. Source CI and merge alone
are not LIVE authorization. No host configuration, secrets, permissions,
services or production data were changed by this PR.

### Candidate source pin continuity
The guarded Drive ingester pins the exact guarded sitemap publisher blob
`d71dd56fa2c816979b5303247d8ec5b45a3877c1` (generator unchanged). The historical sitemap suite installer and
backup upstream provenance retain their original release pins. Historical
regressions verify those Git objects separately from the exact current candidate
bytes; they do not authorize an old installer to deploy this release.
The guarded backup core is `d58ed1d6c3b14f74ddfb0971836477081fd89b3b`
(SHA-256 `cea2e44f7f66e25fd1a84c4085dc463f4727cf959e136b7742acad5667978c91`).
The Job Scanner V13 and Kids V14/V15 historical renderer regressions use
the reviewed V12 Git blob `059ac81b6af5aebb56ebd92a03407a5c28847954`
(SHA-256 `5ca85ae53bdf4fa3b99e21e1a30ddaa077d9e1791505b1e8389ee8587d011735`).
They retain exact successor-delta and rejection tests and explicitly reject
the current guarded core as an unexpected predecessor. The renderer source,
private bindings, historical release pins and deployment gates are unchanged.
No installed source, configuration or importer-image pin is changed by this correction.
