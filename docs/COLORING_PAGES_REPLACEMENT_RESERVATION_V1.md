# Page replacement reservation v1 — source-only
Issue #1641, parent rozkalnsandris/coloring-pages#663. Baseline RPi5_main 4f3892a80e16343050ff3cad6b5cb05410e07594; coloring-pages 6e8851697d0eaba64d5aa438cf25a03053751d87 and its ACTIVITY_REPLACEMENT_LOCK_INTEGRATION_V1.md. This source slice does not enable replacement, install anything, start a container, change a pin or authorize LIVE.

## Candidate state and protocol
The existing lock is /srv/coloring-pages-content/state/drive-ingest/.lock. The fixture model selects a fixed private sibling .page-replacement-reservations (0700), containing active (0700) or retained request-ID directories. This is a candidate location to reconcile with the cross-repository replacement-state contract before activation; it does not change current ADMIN page-request storage. Ordinary writers check for active under the actual exclusive nonblocking flock, including a malformed or dangling-symlink active entry. A missing safe reservation root is normal; unsafe identity or active presence blocks. Never create or replace the lock inode. The model validates same lock/parent/root/active inode and mode/owner, non-symlink paths, bounded canonical JSON records (4096 bytes), and strict lowercase digest/ID/size bindings. Retained directories are checked by exact request ID, not scanned. Full filesystem/ancestor trust and retention/storage bounds remain activation prerequisites.

Binding: request_id (32 hex), raw manifest_sha256, old catalog_sha256, activity_id (seven digits), 1-based page_index 1–12, prepared_sha256/bytes (1–50 MiB), immutable executor_digest (sha256:...), inventory_sha256. The raw manifest digest binds the complete old slot and taxonomy identities. Only trusted internal, independently verified evidence may eventually be passed to an adapter; a hash is not an authorization or proof of a running container.

Exact phases (each independently locked):
- RESERVED: persist active directory first; canonical inventory, immutable 0.json, and current.json are fsynced.
- DISPATCH_INTENT: one durable transition with dispatch_sha256 before any possible launch; no replay, no actual launch in this model.
- LOCAL_VERIFIED: exact outcome COMMITTED or NO_CHANGE, catalogue digest, writer receipt digest and termination evidence digest. NO_CHANGE must preserve old catalogue digest.
- SITEMAP_READY: same catalogue digest, prior/candidate sitemap, generator and executor digests.
- PUBLIC_VERIFIED: same catalogue and candidate sitemap digests, public verification evidence.
- RELEASED: terminal evidence, then move the active directory to the exact retained request ID and fsync. No early release, overwrite, TTL or cleanup.

Each transition writes a new immutable numbered record chained to the SHA-256 of the previous canonical record; then fsyncs a separate current.next and atomically replaces the pointer. A partial write, stray temporary record, missing record, broken chain or stale phase blocks. During any lock gap an active directory remains an exclusion barrier. Kernel lock ownership is independent of the reservation, and release is only after the terminal verification record has been made durable. A lost response or fsync failure is never reported as verified success; no automatic recovery. The source fixture refuses the production root. It does not validate real media, actual container termination, public HTTP or actual runtime inventory. Those proofs must be implemented in later reviewed integration, not inferred from these digests.

## Participant matrix and deliberate exclusions
| Participant | Source disposition |
| --- | --- |
| ADMIN ordinary publish, metadata, taxonomy, archive, restore, delete, synthetic replacement | Common acquire_catalog_lock after actual flock; run_job uses the same acquisition. |
| Classification apply | Guard in acquire_lock. |
| Category/topic public projection | Guard in acquire_lock. |
| Taxonomy expansion | Guard in acquire_lock. |
| Bulk category/topic link apply | Guard after actual flock, before mutation. |
| Drive ingest and sitemap publisher (current release) | EXCLUDED from reservation activation until a new coordinated guarded release is reviewed. Their current exact blobs 8efae4cb66ddb4569686a7b0d4126ac4c01f42b6 and 94055489d4d9bec2621ede1c340f7598b1f4ae01 are explicitly pinned by the existing sitemap-suite upgrade source and tests; no repin or regression weakening. |
| Historical sitemap writer gate and three catalogue hide operators | EXCLUDED until proven unavailable or replaced by reviewed guarded releases; preserve their immutable installer pins. |
| Other direct writers / importer and backup/restore | EXCLUDED until explicit complete participant and consistent backup/restore proof. Unknown participant blocks. |

The five mutable standalone writers embed the identical canonical guard to preserve existing single-file installer contracts without installing a new module. The source tests verify identical ASTs, call sites, ordinary acquisition, reservation exclusion, released handles on error and exact retained legacy blobs. The inventory fixture requires exactly all known participant keys, guarded/excluded status and evidence hashes; incomplete, unknown, reachable unguarded or drifted evidence fails closed. These statuses are requirements, not claims about the deployed host. The fixture has no trusted runtime adapter. In particular, if ordinary pinned Drive ingest or sitemap is reachable, real activation is STOP. Their successor guards, compatible sitemap execution, coordinated lock/reservation protocol across both repos, lifecycle/backup coverage, cross-container proof and explicit rollout/actual replacement authorization remain necessary.

## Validation
Temporary-root tests exercise independent process contention and exit, normal publication guard, inode substitution, malformed state, stale bindings, duplicate dispatch intent, no-change digest, broken transition, legacy writer/unknown inventory rejection and exact source pin preservation. Existing source/CI regressions remain authoritative. No production data, service, pin or permissions are touched.
