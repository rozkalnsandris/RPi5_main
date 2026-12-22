# Composable replacement history — counterpart fixture acceptance

Tracking: RPi5_main #1655, coloring-pages #676 / #677, roadmap #663.
Baseline RPi5_main `0359dffd537043a08fbf0c8f30e2200bbaa09392`.
Accepted counterpart `119a7de95712ed995e8c5de0a23e3788fe9f1097`,
[contract](https://github.com/rozkalnsandris/coloring-pages/blob/119a7de95712ed995e8c5de0a23e3788fe9f1097/docs/ACTIVITY_REPLACEMENT_HISTORY_V2.md).

This is a source-only isolated fixture model, not an installed ADMIN backend,
migration, production writer, backup implementation or rollout. The v1 fixtures,
source pins, worker entry point and #1653 tests remain unchanged.

## Exact identities and trust

The v2 execution adapter independently checks each raw SHA-256 and Git blob
in its PINS table from the accepted counterpart, including the writer, dispatch,
history verifier, importer, print-master, taxonomy helpers, registries and build
requirements. The aggregate writer identity is
`fd4aa435830072ed27a0759520b7a08f9c89a18c3fdd35a584ee971a372c8687`.
The CI checkout is explicitly pinned to the accepted commit; the worker runs
in a fresh interpreter against that bundle and the original reservation/publication
bytes. The versioned executor digest binds the independent retained/lifecycle
source, candidate generator executor and pinned worker. Participant source
identity and eligible ID remain fixture-only; installed reachability is unproven.

The coordinator requires a trusted predecessor checkpoint as a separate argument.
The independent verifier reads immutable commit-time snapshots, validates
per-slot predecessor and unique current tip, exact terminal phase/manifest/registry/
ADMIN/staged/inbox/job/response evidence, and checks the ordered prefix against
that checkpoint. Full bounded inventory validates exact file/directory coverage,
roles, modes and bytes; it does not equate historical snapshots to later
catalogue, metadata or sitemap. V2 stages are explicitly per request. A no-change
request retains the complete terminal chain but no writer job. The next checkpoint
is returned only after independent prospective terminal validation under the
existing flock and exact comparison with the released inventory. The caller must
durably record it outside untrusted fixture inputs before authorizing a subsequent
request. Failure before that checkpoint is accepted blocks later dispatch; there
is no implicit rollback, retry, cleanup, pruning or trust in staged input.

## Coordinated acceptance

CI retains the previous #1653 job and adds the v2 exact counterpart checkout
and integration test. The test exercises actual independent worker processes,
ordinary new-ID importer and guarded ADMIN metadata write, repeated same-slot,
different-slot, different-activity replacements, no-change, retained immutable
media and metadata, loopback HTTP detail/gallery/print/ZIP/sitemap with desktop
and mobile Chromium. It validates real ZIP member bytes and printed canvas pixel
identity from original PNGs; public terminal evidence depends on that observation,
not on constructing the expected response hashes.

The fixture lifecycle independently verifies archive and restored live tips and
preserved bytes; serialized backup/restore validates exact inventory/modes/bytes
and the trusted checkpoint. The actual writer deliberately refuses a missing
history activity and an archived/restored target, including after lifecycle
restore. That refusal is retained; any extension needs a separate reviewed
cross-repository contract.

The optional local smoke-only mode does not exercise browser consumers and is
not acceptance evidence. Exact-head CI and source review determine acceptance;
a synthetic pass never proves actual production operator, existing installed
participant identities, production pin, effective reachability, actual encrypted
backup/restore, or runtime enablement. All such gates remain pending and require
separate owner authorization. No parent closure follows source fixture acceptance.
