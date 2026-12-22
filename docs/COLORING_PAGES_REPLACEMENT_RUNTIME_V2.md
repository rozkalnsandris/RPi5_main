# Coordinated production replacement v2

Tracking #1657 and rozkalnsandris/coloring-pages#676; initial application counterpart
[PR #679](https://github.com/rozkalnsandris/coloring-pages/pull/679) at exact head
`3ec3e6051cbc86b839a2fbfa6dd4714fca0a26b0`. The corrective coordinated candidate is
[coloring-pages PR #680](https://github.com/rozkalnsandris/coloring-pages/pull/680)
head `83e0c26aec1dbd2859aeb63254de170348e56e89`, RPi base
`d69f8ba4254c643bfd9331cb71e5077af049ca28`. Both corrective PRs are one coordinated candidate. Do not merge either independently or regard source acceptance as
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
complete named source identity template and exact root-controlled installed
paths; the source mapping in
`tests/fixtures/coloring-pages-replacement-participant-paths-v2.json` is
independently checked by CI. The root-owned installed contract is
`/usr/local/lib/coloring-pages-replacement/participants-v2.json`.
Every full ADMIN deploy rebinds the participant contract, attestation
identities and runtime pin to the newly installed admin binary together
(the provisioned replacement library is not updated by an ADMIN deploy)
(`scripts/refresh-coloring-pages-replacement-participants-v1.py`, invoked by
the admin installer) and fails unless the catalog API then reports
`replacement_enabled: true` on a provisioned host; updating the admin binary
alone must never silently disable replacement through participant drift.
The V15 private core pin is deliberately null in the tracked template; the
reviewed offline materializer fills only that one pin with the exact generated
successor digest. A raw template is not an installable contract. Installation
of any bytes is **not** authorized by this source PR.

The separately reviewed ACTUAL_RPI5 attestation at
`/etc/coloring-pages-replacement/participants-v2.json` must bind that exact
contract, actual source identities, all actual scheduler/writer reachability
and exclusion/guard evidence, and serialized backup/restore acceptance.
Required keys: schema `replacement-installed-coverage-v2`, scope
`ACTUAL_RPI5`, contract_sha256, scheduler_inventory_sha256,
direct_writer_exclusion_sha256, serialized_backup_restore_sha256, and
participants (exact named set, each with status, source_identity_sha256,
exclusion_or_guard_sha256). The backup-and-restore participant additionally
requires `private_file_fingerprints`, the exact two private backup paths
mapped to the fingerprint arrays from root's `verify-sources` evidence
(device, inode, full mode, UID, GID, link count, size, mtime_ns, ctime_ns).
The application independently hashes all readable root-controlled sources;
for the core and wrapper it instead checks that exact root-attested metadata
under root-controlled ancestors, with root:root 0750 and no file read by
ADMIN. The root wrapper independently rehashes both files against the
runtime-pinned contract before executing a provisioned backup. The root
trust boundary is unchanged; do not broaden permissions or expose private
binding bytes. ADMIN checks the direct host importer is
absent or root-owned non-executable. Root-controlled attestation is an
operator trust decision, not a way to infer unknown schedule coverage or to
self-authorize installed drift. Old uncontrolled copies/direct/scheduled
writers must be excluded at the later LIVE gate. Ordinary authorized
container import remains new-ID-only. Arbitrary owner/root Docker access is
outside the application trust boundary.

### Preserve the accepted V15 backup

Actual [V15 installation receipt #1605](https://github.com/rozkalnsandris/RPi5_main/issues/1605#issuecomment-7669271266)
and the later root hash preflight identify predecessor SHA-256
`0b844e198311ae6cffd07bb34e9233f0797f55838316cf8ab418bb009fa06c9b`.
Do not install the tracked historical V12 `ops/bin/rpi5-backup` over it:
that would lose the already deployed Job Scanner and Kids snapshots. The
standalone offline `scripts/render-coloring-pages-backup-v15.py` accepts only
these exact root-private V15 predecessor bytes and inserts the hook and a
mandatory decrypted archive member check at unique anchors. All other bytes
including private DB bindings, V15 validators, locks, archive encryption,
transport and retention are preserved. CI derives a synthetic V15 through the
unchanged historical renderers and proves the precise reversible source delta;
the actual predecessor, candidate and installed hashes remain owner-gated.
Never commit or print the materialized core or private paths.

Later, under separately authorized root staging and exact reviewed source,
run the materializer with an existing root:root 0700 private staging
directory. It writes exclusive 0600 `backup-core-v15-candidate` and
`participants-v2.json` candidates and emits only their SHA-256 values;
verify and bind them before installing. The actual core and wrapper retain
root:root 0750. Once the candidate contract and runtime pin are provisioned
with ADMIN replacement still disabled, the root backup hook's
`verify-sources` operation verifies both private source digests and returns
only hashes and stable fingerprints. Use these exact fingerprints and
hashes to construct the separately owner-reviewed ACTUAL_RPI5 attestation
after serialized backup/restore and scheduler/exclusion evidence passes.
No raw host source needs to leave the machine; no automatic install, retry,
rollback or cleanup is provided.

The existing serialized encrypted backup wrapper passes its inherited
maintenance descriptor to the existing backup core.
The hook proves the inherited maintenance and backup descriptors each hold a
whole-file exclusive `FLOCK` in Linux `/proc/self/fdinfo/<fd>`, bound to the
exact root-controlled lock inode. The external `flock(1)` acquisition process
may already have exited; its PID is not ownership evidence. No lock is
reacquired and a separate open of the same inode is not accepted. After its backup lock,
the core calls the fixed root-owned hook for an explicitly provisioned
runtime. The hook proves both inherited lock inodes and flock holders,
takes the existing publication lock once, blocks an active reservation,
streams complete content/state/external checkpoint inventory (bytes, modes,
numeric owners, xattrs and exact internal ADMIN hardlink topology; no
symlinks, other hardlinks or cross-filesystem traversal),
independently validates terminal checkpoint history and staged rsync copy,
then allows the core's existing tar/age/transport/retention pipeline to
continue. It does not start a parallel backup system. Offline
`verify-restored` independently checks an extracted disposable payload; it
never applies a restore. Initial backup validation may be run against the
separately provisioned config/checkpoint while ADMIN still lacks the required
installed coverage attestation. No actual host backup or restore in this PR.

Actual read-only RPi5 preflight found 271 existing ADMIN prepared-master/inbox
pairs (542 paths; two links per inode, operator UID/GID, mode 0600, all members
inside the content root). They are created by the existing ADMIN
`hardlink_to_inbox`, not an anomaly to repair or delete. The content inventory
admits only a complete two-member inode group with one exact legacy numbered
PNG in `inbox/` and one `state/admin-publish/jobs/<job-id>/prepared/page-NNN.png`
with the publication lock's non-root owner/group and mode 0600. It records
relative peer paths in both entries and independently verifies stable source
identity. `rsync -H` and the existing tar/age pipeline preserve the pairs;
offline restore compares actual peer topology as well as bytes/metadata and
rejects split or re-paired equal-byte files. All other linked files, external
members, symlinks and linked checkpoint storage remain blocked. No actual
content links are altered by this source correction. Regenerate/bind only the
updated participant contract before rollout; the previously rendered V15 core
bytes are unchanged.

### Existing A4-safe prints

The catalogue contains immutable print-only URLs from the retired A4-safe
migration (`print[-N]-a4-safe-<sha256>.png`). They are baseline print media,
not unledgered replacement revisions. Both independent catalogue-wide
verifiers check the exact activity/slot and bytes against the filename;
indexed preview, first-page alias and thumb checks remain strict. A migrated
activity is still not an eligible replacement target. Ordinary full-SHA
replacement paths require the unique committed tip. Backup retains the
existing files without renaming or re-publishing anything; the real worker,
checkpoint and offline restore regression includes an unrelated migrated
activity. The V15 backup core/transport and checkpoint schema are unchanged.

### ADMIN edit and comparison previews

The existing public preview WebP is intentionally watermarked; its matching
print PNG is already published without the watermark for printing. ADMIN
Catalog/Edit and the old-image comparison use the exact validated print PNG
for each page (lazy-loaded in Edit); the public catalogue cards and immutable
preview/print paths remain unchanged. The old public preview identity remains
bound into replacement confirmations. Missing or invalid print URLs never
fall back to a different slot. When replacement is disabled, an inline
status explains the inactive state on mobile without relying on a tooltip.
No activation guard, backup requirement or authentication boundary changes.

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
The guarded V12 source-only fixture is `abd5dff07328c2e3a20c9518be01cb2b8f7c711d`
(SHA-256 `cf6798052525c60d1c09dea30d454c7f700f065f0398d15e6e827a841f44442e`);
it is not the installed-core candidate for this integration.
The Job Scanner V13 and Kids V14/V15 historical renderer regressions use
the reviewed V12 Git blob `059ac81b6af5aebb56ebd92a03407a5c28847954`
(SHA-256 `5ca85ae53bdf4fa3b99e21e1a30ddaa077d9e1791505b1e8389ee8587d011735`).
They retain exact successor-delta and rejection tests and explicitly reject
the current guarded core as an unexpected predecessor. The renderer source,
private bindings, historical release pins and deployment gates are unchanged.
No installed source, configuration or importer-image pin is changed by this correction.

## First precommit dispatch recovery (#1657)

A read-only investigation found an unresolved DISPATCH_INTENT with a still
unchanged original catalogue/sitemap, empty external checkpoint, zero writer
history, no worker-start/result or worker container, and two unrelated legacy
single-page pointers. The deterministic old-worker current-tip check rejected
those pointers; no retained Docker events were available to establish the
historical process exit reason. The reviewed worker/host recognize exactly
`/media/<id>/print-a4-<sha256>.png` and
`/media/<id>/preview-<sha256>.webp` on singles, only when content bytes match.
They do not change targets, historical multipage grammar, or committed tips.

The worker source aggregate is
`59a1b015c3b66242de9659494de1c80cb78851ca973668ef57a9c2023a8dcda4`.
Worker source/tests alone do not trigger the public application deploy.
A separately authorized, reviewed immutable image, installed runtime/source
participant pins and corresponding coverage attestation are required.

The new offline operator module is **not installed, exposed by ADMIN, or
automatically invoked**. It supports only the very first interrupted request
with a wholly empty checkpoint/ledger and exact DISPATCH_INTENT, not an
ambiguous or post-start failure. A future explicit owner gate must authorize
fencing the existing ADMIN unit (inactive, runtime-masked, no PIDs), proving
the exact named worker absent, and holding the existing root-owned maintenance
then backup flock descriptions and the same publication inode. No process or
container is started by the recovery function. The operator must stage only
the reviewed recovery module in a root-controlled location and import it as
the publication user with the **old, still-installed, verified** runtime libs
and inherited root lock descriptors, before any runtime or participant repin.
The module verifies the existing attestation and executor digest against the
old seal; never substitute new pins into the outstanding request.

`production(token, maintenance_fd, backup_fd)` returns only the digest of
the exact read-only proof; after a separate exact digest authorization,
`production(..., expected_sha256=...)` recomputes it under the same guards.
A different token, nonempty checkpoint, worker-start/result, any alternate
reservation/ledger entry, changed catalogue/registry/sitemap/media, partial
stage, or evidence mismatch blocks. The actual upload remains in its existing
request directory. Archive the original dispatch record, full stage, sealed
evidence, manifest and prepared inbox bytes under
`state/admin-publish/page-replacements/<token>/aborted-dispatch/`. Record
CANCELLED (not VERIFIED/NO_CHANGE); copy the original administrative record,
keep its prepared/upload bytes, then move the unchanged reservation chain
last. No deletion, retry, fabricated terminal chain, checkpoint change or
public mutation. Interruption before barrier release preserves the existing
active reservation; STOP, no automatic recovery retry. Backup/restore keeps
the private archive as ordinary content inventory without treating it as a
committed replacement. Subsequent requests must be newly prepared, never replay
the cancelled token. Actual service fencing/unfencing, recovery, install,
repin and subsequent user replacement remain separately owner-gated; this PR
performs none of them.
