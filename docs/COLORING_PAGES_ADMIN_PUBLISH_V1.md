# Ausmalwiese admin ZIP publisher v1

## Multi-page title and number-set suggestions (#1635)

After explicitly selecting Multi-page activity, the editable German title is prefilled from a meaningful ZIP name. For number sets `zahl-01-eins.zip` through `zahl-10-zehn.zip`, the ZIP digit and German word and every numbered worksheet filename must agree. The title is `Die Zahl N – Schreiben, zählen und üben`; conflicting or ambiguous number identifiers require manual input. Reordering does not change the title; manual title edits survive mode switches within the current upload and a new ZIP resets the draft. No grouping is inferred.

The current verified managed taxonomy and category-topic links determine suggestions; the number-set rule selects Lernen / Zahlen lernen only for the exact existing evergreen Topic and sole explicit link to Lernen. Missing, stale or conflicting metadata leaves a manual review requirement. No Topic or link is created by Upload. Separate owner-authorized setup in the existing Categories management UI: create managed v2 Topic ID `zahlen-lernen`, label `Zahlen lernen`, kind `evergreen`, icon `🔢`, legacy terms `zahlen lernen`, `zahl schreiben`; then explicitly link it under `lernen`. Fresh registry SHA/If-Match, verified importer capability, shared lock and operator authorization are required for each mutation. No automatic reclassification or publication. This UI-only change requires separately authorized guarded UI-only deployment after merge; the existing backend and immutable importer pin are unchanged.

## Ordered multi-page ZIP activity (#1633) — source-only

Upload one ZIP containing 2–12 top-level PNG drafts, select **Multi-page activity — one item for this ZIP**, enter one German title, review every page and adjust the order using the labelled Up/Down buttons. Choose the shared existing Categories/Topics and explicitly confirm one activity. Example: one ZIP with three worksheets for `Die Zahl 3` produces one card/detail ID and three printable pages; the next number is a separate ZIP. The default **Single pages** behavior remains unchanged. ZIP member order is the initial order; grouping is never inferred from filenames, and nested ZIPs and manifests remain forbidden.

The optional `POST /api/jobs` payload adds exactly `mode: "multi-page"` and `page_order` (complete unique permutation of the selected upload's `index`, `sha256`, `size_bytes`). `titles` has exactly one value. The protected backend validates those identities against the staged files, checks the pinned importer positional multi-source capability and taxonomy before job creation and again under the existing lock, and verifies all staged bytes and all prepared A4 masters before allocating one ID. The persisted job binds ordered prepared hashes/bytes and the planned activity ID before materializing any indexed inbox file. One importer invocation uses ordered `<id>-<index>.png` paths and explicit ID, preserving the existing image pin and all taxonomy flags. Success requires matching indexed original hashes/bytes, the exact one ordered `pages[]` entry locally and in the public catalogue, every preview/print derivative, thumbnail and detail HTTP check. An exact repeated multi-page job request restores the same persisted job, including terminal state; a conflicting request fails closed. No automatic import retry, rollback, cleanup or overwrite.

**Lifecycle (owner decision 2026-12-27):** the catalog button is **Delete**, not Archive: `POST /api/catalog/delete` permanently deletes a live entry in one step; the UI asks a single “Really delete?” press (owner decision 2026-12-27, no typing), while the API still binds the exact ID + literal `DELETE`, which the UI sends itself, after validating every file and persisting the delete-prepared tombstone. Permanent deletion covers the whole per-page media and originals directories (including versioned filenames), the single `<id>.png`, indexed multi-page `<id>-<index>.png` inbox files and retained `replacement-*-<id>-<index>.png` inbox copies. Archive/restore remain available for previously archived entries and no longer refuse revised (versioned) activities: archiving only moves the catalog entry, and the private replacement ledger under `state/activity-page-replacement` is retained history that is never deleted by lifecycle operations.

**Release gate:** source and synthetic tests only; exact reviewed merge and separately owner-authorized guarded **full** ADMIN installation/restart, fresh pinned capability and sanitized verification required. No image repin, real ZIP upload or LIVE verification in this source lane. The consumer README's historical single-only ADMIN statement must not be used as evidence of deployment; cross-repository documentation synchronization is separate. Design references: [W3C WAI grouping related controls](https://www.w3.org/WAI/tutorials/forms/grouping/), [MDN file input](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/input/file), [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).

## Compact Upload and Catalog/Edit controls (#1584) — source-only

Upload suggestion actions wrap in a compact flex row with 8px spacing, 13px labels and 36px minimum button height. The shared Category/Topic selectors in Upload and Catalog/Edit have 40px minimum summary height, 36px typical chip height and 32×32px remove buttons with a 17px icon. Long labels can wrap without clipping; native controls, focus styling, hidden/disabled states and 44px checkbox rows remain intact. Global primary/destructive action sizing, all suggestion JavaScript, registry checks, payloads and publication confirmations are unchanged.

Design references: [W3C WCAG 2.2 Target Size (Minimum), AA](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum) (24×24 CSS px minimum with stated exceptions); [Target Size (Enhanced), AAA](https://www.w3.org/WAI/WCAG22/Understanding/target-size-enhanced) (44×44 CSS px, with exceptions); [MDN flex-wrap](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/flex-wrap). The compact secondary targets are above the AA size minimum, not a claim of AAA or full WCAG conformance.

Offline verification: focused source assertions in `tests/test-coloring-pages-admin-navigation.cjs`; synthetic isolated Chromium component fixture at 320×892, 412×892 and 1440×900 passed size, hidden action, long-label wrapping, horizontal overflow and keyboard disclosure checks. This fixture uses the relevant CSS and synthetic content, not a full app render or deployed ADMIN proof. Merge and guarded UI-only installation are separate owner gates; no backend or service restart required by this UI change.


## Catalog Category → Topic discovery (#1313) — source-only

The protected Catalog has a native labeled Topic select alongside Category/title/ID search, a Reset control, responsive keyboard controls and live result/Topic hint text. Category changes reset the Topic value; search, category and topic filters intersect without touching pagination, Edit or Archive. The Topic filter stays disabled when the Catalog or canonical taxonomy is missing. Failed Catalog loads clear stale filter choices.

When Category is selected, Topic options combine explicit saved association links with actual Topic metadata on matching published pages. Historical used Topics without an explicit link are labelled legacy/unlinked, never inferred as registry links. When link status is unknown, the label explicitly says link status unavailable. With all Categories selected, only Topics actually used on Catalog pages are offered. Zero saved links do not erase legacy page metadata. Filtering is GET-only; there are no source changes to catalog, registries, API or application files outside this UI, test and document scope.

Design references: W3C WAI form labelling, GOV.UK Select, and MDN native HTML select. Merge and UI-only LIVE deploy remain separate owner gates.

## Bulk Catalog classification review (#1341) — source-only

The existing protected Catalog section has **Analyze Catalog** / **Review classifications**. No proposals are generated until requested. The module sends only same-origin GETs with the existing ADMIN marker to the complete Catalog, public taxonomy, managed Categories, managed Topics and explicit private links registries. SHA-256 and count/ID checks fail closed on stale or incomplete snapshots; analysis repeats a catalog/taxonomy/link digest read. A catalog refresh invalidates in-memory review. No external AI provider, browser persistence, publication, catalog edit or runtime mutation is used.

Normalized German title words/phrases, canonical Topic labels and legacy terms produce conservative proposals. An exact unique matching Topic must have an unambiguous linked Category; otherwise the row is **Needs review**. Existing valid ordered multi-category and multi-Topic assignments are retained. At most one sole linked secondary Category is proposed; no deletion. Previews, title, ID, current and suggested assignments, reasons, Approve/Reject/Defer, search, status filter and pagination are provided. Optional checked-row approval requires explicit confirmation.

**Export reviewed dry-run JSON** repeats protected hash verification and includes canonical catalog/taxonomy/link hashes, exact Category/Topic/link revisions, counts, approved ID/before/after/reason and proposal decisions, but no titles, media, credentials or visitor information. It is **DRY_RUN_ONLY**, without an apply endpoint. A future bulk apply requires a separate reviewed operator, exact owner authorization, frozen hash/lock/job preconditions and one atomic write; not part of #1341. The source-only #1396 bridge `scripts/ausmalwiese_catalog_classification_review_to_apply_v1.py` accepts only a complete review (`pending=0`), validates that `approved_changes` exactly matches the reviewed decisions, and emits the deterministic apply manifest to stdout; it does not stage or apply anything.
Historical catalog IDs are validated with the backend canonical ID syntax (`[a-z0-9]+(?:-[a-z0-9]+)*`), so legacy non-7-digit IDs remain reviewable; the newer seven-digit publication policy is not retroactively applied to existing catalog entries.

Offline regression: node tests/test-coloring-pages-admin-classification.cjs. ADMIN source workflow includes this test. Merge and UI-only deployment are separate owner gates.

## Multiple canonical topics (#1287) — source only

Upstream `coloring-pages#434` was owner-merged as source `1b292b238f491269fa11387b32f9d2742fc3aea1`. The canonical GitHub Actions image-build log recorded immutable image `ghcr.io/rozkalnsandris/coloring-pages@sha256:9ada5cdeca92627b195fa2897ce8e6c6921b47d5cb1cacc90ce6b8c59e6d8a9a` (not a LIVE proof).

The protected ADMIN upload and Catalog/Edit flows accept ordered canonical `topics[]`, retain one optional legacy `topic` first ID, and use accessible native `details/summary` containing `fieldset/legend` and ordinary checkboxes. The upload and edit selections have removable chips; incompatible topics are removed when corresponding categories disappear, while compatible selections and their relative order remain. The native checkbox controls handle keyboard navigation and do not rely on custom ARIA listbox keyboard models or the OS-native single-select dropdown.

ADMIN validates all requested topics against the *live exact taxonomy version* and selected category kinds before job creation and again under the publication lock. For multiple topics, it read-only probes the **pinned image** for exact topic registry IDs and `--additional-topic` CLI support before job creation and again under the lock, rejects any mismatch, passes `--topic` for the first ID and `--additional-topic` for subsequent IDs, and verifies every selected topic was persisted in order. The Catalog editor preserves all existing topics unless explicitly changed; old single-/no-topic submissions remain valid and cannot silently truncate an existing multi-topic entry. Archive snapshots may be read without network taxonomy, while public write validations remain strict.

This feature requires **owner merge and separate owner-authorized guarded ADMIN full installation and restart** because the backend/image changes; `ui-only` is not permitted. GitHub image pin or CI does not prove RPi5 LIVE. No ZIP upload, catalog modification, publication or LIVE operation is authorized by source work alone.

Accessibility references: https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/details ; https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/input/checkbox ; https://www.w3.org/WAI/ARIA/apg/patterns/listbox/ .


Issue: RPi5_main #1149.

## Managed runtime category administration — #1291

The protected ADMIN Categories route supports create, German label edits and guarded
deletion of unused custom IDs. It uses GET /api/categories/manage and POST
/api/categories/manage with the existing same-origin marker and CSRF protection,
a strong If-Match SHA256 precondition (stale returns HTTP 412), exact action-key
allowlists and fixed canonical filesystem paths. The six structural IDs cannot
be removed. Current catalog plus complete archive membership (primary and
secondary) protects referenced categories. Pending publication jobs also block
writes. The same publication lock serializes category, catalog and importer
changes, with atomic fsync/write/replace. Failure after the first filesystem
mutation requires STOP without cleanup, rollback or retry; orphan staging blocks
future edits until reviewed. Successful changes refresh Add pages and
Catalog/Edit selectors; IDs do not change on label edits.

Activation is deliberately fail-closed: the source-only feature cannot write
until coloring-pages#436 is merged and separately deployed, the managed v2
public file is initialized under owner authorization, and the exact immutable
pinned importer image proves the same registry SHA256 and
--categories-sha256 support. No host seed, permissions, Docker image repin,
LIVE ADMIN full service install/restart, merge or publication is authorized
by this PR. UI-only deployment is not suitable for the backend change.

## Canonical category and topic selection (#1276)

ADMIN reads exactly the deployed public `https://ausmalwiese.de/categories.json` and
`https://ausmalwiese.de/topics.json` registries. Fixed URLs, schema, unique
IDs, bounded payloads and SHA-256 combined version are enforced before the
protected `GET /api/categories` offers a category plus optional topic.
New deployed registry items appear in the ADMIN menu without duplicated
hard-coded Python or JavaScript category tables. Topic kind is aligned with
the public filtering contract: seasonal topics under `jahreszeiten`, other
topics under other categories. Explicit topic selection (not title inference)
is passed through job state to every ZIP page as importer `--topic`,
and verified in the resulting `catalog.json` entry. Legacy records with no
explicit `topics` remain supported, and edit/archive/restore do not erase them.

**Dependency and rollout status (verified 2026-10-29): satisfied.**
The reviewed `coloring-pages` dependency is source
`e16ccf09e04bff3004a41a87e22e900472cb9e4a` in immutable image
`ghcr.io/rozkalnsandris/coloring-pages@sha256:c6a51aa4ffcf3911e8d4118fbbedfd153e155fe4fcf5a8485ea539d238b9a049`.
It exposes both public category/topic registries and supports importer
`--topic` persistence. The reviewed ADMIN publisher was rolled out from
`RPi5_main@b57a845b4dae5c6184ab78a96979a01616fc8343`; live
`GET /api/categories` returned the canonical German category labels and
topic registry after the bounded taxonomy User-Agent compatibility fix.
The protected ADMIN publisher still rejects unavailable/stale taxonomy or an
incompatible pinned importer **before content mutation**, retaining the print
prepare/validate gate, shared lock and no-retry semantics. This verification
does not authorize an actual ZIP publication or any unrelated LIVE mutation.

## Multiple category ADMIN picker — issue #1281 (source-only)

The public prerequisite is `coloring-pages#432` (merged source
`5d67bd1957ec95fb3aaa185cc930d6ea116f67b2`). The RPi5 public container
was verified by the owner with matching immutable digest
`sha256:080270f8bf7e98bb2da0cfbfd71434238edbf3ce78f6f5ad10e66c87b3e6b777`,
`/health=200`, and `/ready=200`.

At upload Step 3, choose one or more canonical categories. Selected category
chips retain order: the first is the primary `category`, all selected values
appear in ordered `categories[]`. Remove buttons are keyboard accessible and
move focus back to the native selector. Removed categories become available again.
No selection means Publish is disabled. Topics are optional but must be
explicitly linked to a chosen category: seasonal topics link only under
`jahreszeiten`, evergreen topics under nonseasonal Categories. Removing a
category leaves an incompatible selected Topic visible with a warning and
blocks publishing until the selection is deliberately corrected. A missing or
invalid private link registry also blocks new writes. Each ZIP PNG receives the
same ordered categories in its own one-page activity.

The Catalog and Archive display all selected category labels and the Catalog
filter matches any assigned category. Editing permits category chip changes;
existing valid but currently unlinked topics are retained for unchanged
memberships. Changed memberships with unlinked Topics block saving rather
than silently clearing selections. Other metadata, archive snapshots, restore,
IDs, assets and legacy single-category records remain intact. The protected API validates exactly one primary, up to six
distinct canonical IDs, canonical taxonomy SHA-256 and topic compatibility
before job creation and again under the existing shared publication lock.
The importer receives repeated `--additional-category` flags for secondaries.
For each imported ID the catalogue is checked for exactly one matching entry,
the ordered categories and any explicit topic.

**Release gate:** PR #1282 intentionally retained the old ADMIN importer
pin `sha256:c6a51aa4ffcf3911e8d4118fbbedfd153e155fe4fcf5a8485ea539d238b9a049`. Follow-up issue #1283 repins the **source**
to the reviewed `sha256:080270f8bf7e98bb2da0cfbfd71434238edbf3ce78f6f5ad10e66c87b3e6b777` image (public source
`5d67bd1957ec95fb3aaa185cc930d6ea116f67b2`), which exposes repeatable `--additional-category`.
The public RPi5 container digest and /health+/ready were verified by the owner;
that evidence **does not** prove the protected ADMIN publisher is installed.
The runtime still requires a read-only canonical registry and CLI capability
probe **before job creation** and again under the publication lock before
staging/ID allocation. A source commit/merge does not install or restart ADMIN.
Before multi-category publication is considered operational, the exact new
RPi5_main source must be merged, the ADMIN full installer separately authorized
and run with active-job/lock preflight, and runtime identity, readiness and the
pinned importer capability verified. No real ZIP upload, content mutation,
new permissions, retries, rollback or cleanup are authorized by this source change.

## Owner workflow

1. ChatGPT creates approved coloring-page PNG drafts and packages them into one ZIP.
2. The owner opens the protected Ausmalwiese ADMIN page. The admin interface is English, uses the same Baloo 2/Nunito typography as the public Statistics/Traffic dashboards, and provides one header navigation containing Overview, Add pages, Catalog, Archive, Activity, Statistics and Traffic. Below 1200px, the same navigation opens with the Menu button; Escape or choosing a link closes it. The active admin section remains highlighted, including Catalog while editing.
3. Open **Pievienot**, upload the ZIP and inspect the private previews/titles.
4. The owner explicitly chooses one or more canonical categories; the first is primary.
5. Press **Sākt publicēšanu**.
6. The browser polls the job status while RPi5 performs print preparation, validation, ID allocation, import, derivatives/catalog update, sitemap refresh when enabled, and public verification.
7. PASS shows each published activity ID and direct `https://ausmalwiese.de/detail.html?id=<id>` link.

The public Ausmalwiese container stays read-only. This service binds only to `127.0.0.1:8765`. The owner-approved canonical external hostname is `admin.ausmalwiese.de`; its Tunnel/DNS route and exact-owner Cloudflare Access protection are separate owner-gated LIVE work.

## Admin navigation

The protected single HTML document provides separate addressable screens. Hash routes work on the existing root handler without new service routes, ingress changes or a framework:

| Address | Screen |
| --- | --- |
| `/#overview` (default) | Overview with catalogue/archive counts and shortcuts |
| `/#upload` | ZIP upload, previews, category selection and publication progress |
| `/#catalog` | Search, category filter and 24-entry catalogue pages |
| `/#edit/<encoded-id>` | Dedicated editor with thumbnail, metadata form and public-page link |
| `/#archive` | Restore and existing guarded permanent-delete actions |
| `/#activity` | Seven-day activity log |
| `/#stats` | Engagement, QR, campaign counters and page rankings |
| `/#traffic` | Traffic, Instagram attribution, views and crawler summaries |

All screens use one admin navigation, public-site link, Nunito body text and Baloo 2 display typography. Statistics and traffic are native hash routes in this same shell. The layout takes inspiration from [Tabler](https://tabler.io/) task navigation and compact content lists; no template code, Bootstrap dependency or new runtime asset is added.

Search/category/page state and staged upload titles survive section changes within the document. Browser back/forward and direct editor links select the correct screen. Leaving a dirty editor requires confirmation; leaving/reloading the document also warns about an unsubmitted upload or active publication. An active job is linked from every screen and retains the existing reload recovery/polling flow.

The editor freezes its catalogue ETag when the fields are populated. A 412 preserves the draft, displays a focused error and disables resubmission until the owner opens a fresh editor from the catalogue. Background catalogue reads cannot silently rebase an edit. Publication status messages are separate from catalogue errors.

Validation: `python3 tests/test-coloring-pages-admin-publish-v1.py` includes offline Node.js behavioral checks in `tests/test-coloring-pages-admin-navigation.cjs`; Node uses only built-in modules. Browser validation should use local synthetic API fixtures for navigation, save, stale-write and responsive checks. No production mutations are needed to review the interface.

UI source changes do not deploy themselves. Use the existing separately authorized UI-only installation path after review/merge; no service/API/authentication change is part of this navigation update.

## ZIP contract

The upload is raw `application/zip`. ZIPs contain 1–20 top-level PNG files only. The service rejects nested paths/traversal, directories, hidden names, duplicate names, encrypted entries, symlinks/special files, non-PNG files, oversized archives/members/uncompressed totals, and excessive compression ratios. It never calls `extractall`; validated members are streamed into generated private staging names.

The ZIP is a **draft handoff**, not a print-master package. It contains no JSON manifest, category metadata, publication ID, preview, thumbnail, checksum file, PDF or other member. Filenames provide only the editable initial title shown in ADMIN. The owner chooses the canonical category in the protected UI.

PNG geometry follows the existing Coloring Pages authoring contract (portrait/landscape, short side >=800 px, long side >=1100 px, accepted A4-like/2:3 ratio). By default each PNG in ADMIN v1 is one independent single-page activity. The explicit #1633 multi-page mode binds one ordered activity in the job request; the ZIP itself remains only a PNG handoff.

## Publication boundary

Publication is serialized with the existing Drive ingest lock:
`/srv/coloring-pages-content/state/drive-ingest/.lock`.

The current immutable Coloring Pages image is used for:
- `coloring-pages-print-master prepare`
- `coloring-pages-print-master validate`
- `coloring-pages-import`

The ADMIN source pin targets reviewed application source `5d67bd1957ec95fb3aaa185cc930d6ea116f67b2` and immutable image `ghcr.io/rozkalnsandris/coloring-pages@sha256:080270f8bf7e98bb2da0cfbfd71434238edbf3ce78f6f5ad10e66c87b3e6b777`. The pinned image includes the canonical public category/topic registries, importer `--topic` persistence (#1276), and repeated `--additional-category` (#1281). This is a source-state statement, **not** evidence that the protected RPi5 ADMIN service has been updated; separately authorized guarded LIVE installation and verification remain required.

### Mandatory print-quality gate

Every uploaded PNG is an authoring draft. Before any publication ID allocation or import, the ADMIN job must complete this exact fail-closed order for the whole ZIP:

1. run `coloring-pages-print-master prepare` for every uploaded PNG;
2. run `coloring-pages-print-master validate` for every prepared PNG;
3. require `VALIDATE_PRINT=PASS` for every prepared page;
4. only then allocate IDs and begin import.

The prepared publication master must satisfy the canonical Coloring Pages media contract:

- exact `2480×3508` portrait or `3508×2480` landscape A4 raster;
- RGB with no alpha;
- approximately 300×300 DPI metadata;
- exact `#FFFFFF` complete outer page border;
- complete 15 mm / 177 px exact-white artwork-safe bands on every edge;
- source aspect ratio preserved and artwork centered in the safe area;
- transparency composited onto white;
- near-neutral AI whites normalized to exact white;
- Pillow LANCZOS resampling;
- only the reviewed conservative UnsharpMask sharpening.

Any prepare or validate failure is a STOP **before ID allocation/import**. The prepared master SHA-256 and exact byte size are recorded only after validation PASS.

This technical gate does not determine editorial quality. Wrong anatomy, wrong wording, unwanted decoration, non-coloring artwork or other visual defects remain the Chat/owner review responsibility before ZIP upload.

New IDs are random seven-digit values and are checked against fresh live catalogue state **and every valid ADMIN archive/tombstone ID** before import. This prevents reuse of permanently deleted IDs. A prepared master is handed to the existing inbox without overwrite. Each successful import produces the normal private original and public thumb/preview/print derivatives.

After committed imports the installed sitemap publisher is invoked only when its existing reviewed enable marker is present. Sitemap freshness is best-effort, matching the current Drive-ingest behavior; it does not roll back a successful content import.

Final PASS requires local derivative checks plus HTTP 200 for catalog, thumb, preview, print and the detail page.

## Failure and recovery model

No automatic retry, requeue, rollback, cleanup, overwrite or alternate publication path occurs after production mutation starts. If a later page in a ZIP fails, the job records the exact already-succeeded subset and stops.

The ADMIN browser persists only the active `job_id` in same-tab `sessionStorage`. Reloading the tab restores that server-side job and resumes status polling; the ZIP bytes and publication state remain server-side. If browser status polling hits a transient fetch/Access/network error, the UI keeps the current job visible and retries with bounded exponential backoff up to 10 seconds instead of permanently stopping after the first failed poll.

The backend exposes `GET /api/jobs/active` for recovery when the same-tab key is unavailable. A POST that encounters one genuinely active job restores/returns that job instead of creating a second publication. The shared `fcntl.flock(... LOCK_EX|LOCK_NB)` remains the authoritative publication serialization boundary and is not weakened.

At service startup, any persisted job still marked `queued` or `running` belongs to a previous process lifetime and is fail-closed to terminal `failed` with `interrupted=true` and source-controlled error `publication interrupted by service restart`. Existing `results` are preserved byte-for-byte in job state and rendered in the UI as the partial succeeded subset so the owner can see already imported/published IDs and avoid accidental duplicates. Startup reconciliation never retries, requeues, deletes, rolls back or cleans up content.

## Diagnostic logs

The ADMIN service writes privacy-bounded structured diagnostics to:

```text
/srv/coloring-pages-content/state/admin-publish/logs/admin-publish.log
```

The log directory is owned by `andris:andris` with mode `0700`; log files are mode `0600`. Python stdlib `logging.handlers.TimedRotatingFileHandler` rotates at UTC midnight. Rotation uses daily files, while explicit age pruning removes only files matching `admin-publish.log` or `admin-publish.log.YYYY-MM-DD` once they are older than seven days. Pruning runs at startup and around normal log emission so an idle service cannot retain stale ADMIN diagnostics indefinitely. No global `journald` retention setting is changed.

Allowed log metadata is bounded to diagnostic identifiers and timings: UTC timestamp, severity, event, process id, job/upload id, page index/count, step name/status/duration, tool name, timeout/exit status, allocated public page id, sitemap/public-verification phase, terminal job status, stale-job reconciliation and partial result count.

## Publish-path simplification (2027-01-01)

Single-page publication jobs accept three optional request fields:

- `titles_en` — a list parallel to `titles` (each entry `null` or a title).
  After a page is imported, the worker writes the English title directly
  into the catalogue record as `translations.en.title` under the shared
  publication lock, so the site renders the EN title from the catalogue
  itself and no follow-up title pull requests are needed.
- `page_taxonomy` — a list parallel to the uploaded pages; each entry may
  carry `category`/`categories` and `topic`/`topics` and defaults to the
  job-level selection. A mixed batch (one topic per page) is one job.
- `new_topics` — up to four `{topic, category}` specs that create the
  topics and their category links inside the job before the first page is
  imported, so a new topic and its first page publish in one build without
  the former bootstrap deadlock (taxonomy validation reads the live site,
  which only learns the topic from the same build).

The job steps now trigger the Cloudflare Pages sync **before** the public
web verification, and verification polls the origin (10 s interval, 5 min
budget) instead of checking once about a second after import. A job that
reaches the live site therefore ends with the truthful `published`
status instead of the former formal verification failure.

The logger never records request/response bodies, HTTP headers, cookies, Cloudflare Access identity/tokens, credentials/secrets, environment variables, ZIP/PNG bytes, raw file contents, wholesale subprocess stdout/stderr or unsanitized tracebacks. Logging initialization is fail-closed before the service accepts publication jobs; a safely initialized diagnostic log is therefore part of the ADMIN runtime preflight, not an optional debug side channel.

## Catalogue management extension (issue #1172)

The same protected ADMIN service also provides a minimal catalogue manager. This deliberately reuses the existing loopback listener, Access boundary, publication lock, diagnostics and installer instead of introducing a database, framework, second service or second port.

### Catalogue read model

`GET /api/catalog` reads the current LIVE `catalog.json` and returns only fields needed by the ADMIN UI. The response includes a strong SHA-256 validator as both `catalog_sha256` and an HTTP `ETag`. The browser must reload before a mutation whenever that validator changes.

### Metadata edit

`POST /api/catalog/edit` may change only:

- `title`;
- `category`;
- `age`;
- `difficulty`.

The request must include the exact current catalogue validator through `If-Match`. Server-side validation enforces exact request keys, valid catalogue ID syntax, the canonical category allowlist, allowed age/difficulty values and the existing bounded Unicode title rule. A stale validator fails with HTTP 412 before mutation.

The service acquires the same shared publication lock used by publication before any catalogue write. This prevents an ADMIN metadata edit from racing a publication/import operation. The candidate catalogue is written to a same-directory exclusive temporary file, fsynced, atomically replaced with `os.replace`, then hash-verified.

### Reversible archive / restore (issue #1174)

`POST /api/catalog/archive` replaces the former one-way unpublish action. The owner must type the exact activity ID as confirmation and provide the current catalogue `If-Match` validator.

Before the catalogue entry is removed, the service writes a private owner-only archive record under:

`/srv/coloring-pages-content/state/admin-publish/archive/<id>.json`

The archive directory is mode `0700`; records are mode `0600`. A record contains the complete catalogue entry needed for restoration, timestamps and catalogue hash provenance, but never copies media/original bytes.

Archive state is fail-safe and explicit:

1. `prepared` — the restorable record is persisted before catalogue removal;
2. `archived` — catalogue removal completed and the new catalogue hash is recorded;
3. `restored` — restoration completed; the same archive record cannot be restored again.

A `prepared` record whose ID is absent from the live catalogue remains restorable if the final state-marker write was interrupted. A duplicate archive record for an ID is rejected instead of overwritten.

`GET /api/archive` returns only active restorable records and safe catalogue-display fields.

`POST /api/catalog/restore` requires the same exact-ID confirmation and current `If-Match`. Restore is rejected if the ID already exists live, the archive state is not restorable, or the archived title/category/age/difficulty no longer passes current validation. Successful restore atomically writes the catalogue, marks the private archive record `restored`, and runs the existing best-effort sitemap refresh.

Archive/restore never deletes or rewrites:

- public media files;
- private originals;
- inbox or receipts;
- Drive files;
- analytics/engagement data.

Physical media/original deletion is available only through the separate guarded archive-delete contract below.

### Guarded permanent delete (issue #1178)

Permanent Delete is intentionally available **only after a completed archive**. It is not a live-catalog action and it is not a bulk action.

The browser sends `POST /api/archive/delete` with:

- the exact activity ID;
- a second exact-ID confirmation;
- the literal confirmation phrase `DELETE`;
- the current strong catalogue validator through `If-Match`.

The backend acquires the same shared publication/catalogue lock, re-reads the current catalogue, requires the ID to be absent, and requires the private archive record to be exactly in `archived` state.

Before the first file deletion it validates the complete physical target set. Only these paths are eligible:

- `/srv/coloring-pages-content/originals/<id>/`;
- `/srv/coloring-pages-content/public/media/<id>/`;
- `/srv/coloring-pages-content/inbox/<id>.png`, only when that exact regular file exists.

The originals/media targets must be exact direct-child directories under their canonical roots, not symlinks, owned by the ADMIN runtime user, and contain direct regular files only. The delete inventory is bounded to at most 128 files and 1 GiB total. Nested directories, symlinks, special files, owner drift, inode/path drift or target-content drift fail closed.

The archive lifecycle extends with:

1. `archived`;
2. `delete-prepared` — persisted **before** any physical file mutation, with bounded counts/bytes only;
3. `deleted` — terminal tombstone after all exact-ID production files are gone.

Once `delete-prepared` exists, automatic restore and another delete attempt are forbidden. The ADMIN UI keeps that item visible as interrupted/manual-review state. There is no automatic retry, rollback, cleanup, second delete pass or alternate mutation path.

A successful delete keeps the private `deleted` tombstone permanently. It is hidden from the normal archive list, but its ID stays reserved. ADMIN ID allocation now excludes every valid archive/tombstone ID as well as every current catalogue ID, so a permanently deleted ID cannot later be randomly reused.

Permanent Delete does **not** remove or rewrite:

- `catalog.json` (the item was already archived and absent);
- archive/tombstone metadata;
- upload/job history;
- diagnostic logs;
- analytics/engagement data;
- Drive files or receipts;
- unrelated inbox/media/original paths.

The sitemap does not need another mutation here because the catalogue item was already removed during Archive.

### Browser mutation security

All state-changing ADMIN requests are POST-only and require:

1. the existing `X-Ausmalwiese-Admin: 1` marker;
2. a per-process 256-bit in-memory CSRF token obtained through same-origin `GET /api/session` and sent in `X-Ausmalwiese-CSRF`;
3. Fetch Metadata that is not cross-site when the browser supplies it;
4. an allowed `Origin` when the browser supplies one.

The public ADMIN route must remain protected by exact-owner Cloudflare Access. SameSite cookies are defense-in-depth; they do not replace the application mutation checks above. The service does not emit CORS allow headers.

The ADMIN HTML also emits deny-framing, no-referrer, no-sniff, restrictive permissions policy and a same-origin Content Security Policy compatible with the current single-file UI.

### Audit trail and activity view

Successful catalogue edits, archive and restore actions are recorded in the existing private seven-day ADMIN diagnostic log using bounded metadata only: activity ID, action, archive state, changed field names and catalogue SHA-256 before/after. Request bodies, titles, HTTP headers, cookies, Access identity/tokens, credentials and raw catalogue contents are not logged.

Issue #1174 adds `GET /api/activity`, a read-only sanitized view over those existing seven-day log files. It never returns raw log lines. The service accepts only the logger's known field set, then exposes a smaller presentation allowlist. Any malformed JSON, unexpected field, unsafe type or overlong value fails closed. Reading is bounded to 2 MiB per log file, 4 MiB total and at most 200 newest events. The endpoint does not delete logs or change retention/journald settings.

### Simple deployment boundary

Issues #1172 and #1174 add no deployment mechanism. Backend changes reuse the existing guarded `full` installer and therefore require a later separately authorized SSH/runtime install and service restart. The `ui-only` mode is insufficient for this extension because the backend API changes too. Source merge itself never installs or restarts the ADMIN service.

Security references used for this design:

- OWASP CSRF Prevention Cheat Sheet;
- OWASP REST Security Cheat Sheet;
- OWASP Input Validation Cheat Sheet;
- OWASP Logging Cheat Sheet;
- RFC 9110 conditional requests / `If-Match`;
- Cloudflare Access authorization-cookie documentation;
- Python `http.server` security warning. The stdlib server remains acceptable here only inside the existing loopback + exact-owner Access boundary; it must not be exposed directly.

## Safe ADMIN updates

The reviewed installer has two explicit modes.

- `full` is the runtime install/update path. If the ADMIN service is already active, the installer must acquire the shared publication lock and require `GET /api/jobs/active` to report idle before the first installed-file mutation. A busy publication lock, an active queued/running job, an unreadable/invalid status response, or any uncertainty is a STOP before install or restart. A successful full update restarts the service only after that preflight. After `systemctl is-active` succeeds, the installer gives the local root endpoint one bounded readiness window: up to 10 attempts, each capped at 0.25 s, with 0.25 s between failed attempts, for a worst-case window of 4.75 s. HTTP success ends the wait; exhaustion is a terminal installer failure and does not trigger a second restart or installer retry.
- `ui-only` replaces only the static ADMIN `index.html`. It requires the service to be active and the installed font files to match their pinned hashes. It performs no `daemon-reload` and no service restart, so routine HTML/navigation changes do not interrupt publication jobs.

Neither mode retries, requeues, rolls back or cleans up publication state. The `ui-only` confirmation token is deliberately distinct from the full publisher-install confirmation so a static update cannot silently widen into a runtime restart.

## One-command guarded SSH deploy (issue #1176)

The ADMIN service deliberately does **not** become a generic SIMPLE-DEPLOY Compose target. SIMPLE-DEPLOY v1 is image/Compose based and explicitly forbids arbitrary shell/argv and unrelated systemd mutation. Widening that shared executor to run a host installer would weaken its trust boundary.

Instead, issue #1176 adds one target-bound wrapper:

`scripts/deploy-ausmalwiese-admin-v1.py`

It accepts only:

- `--expected-source-sha <40-lowercase-hex>`;
- `--apply`.

The wrapper requires root, exact clean `main`, the exact GitHub origin, and HEAD equal to the supplied SHA. It then invokes the reviewed full installer exactly once with its fixed confirmation token and `full` mode. It does not accept arbitrary command, path, environment, installer mode or extra argv input.

All mutation safety remains owned by the existing installer: shared publication lock, active-job idle check, exact clean checkout, one restart/start path and bounded readiness window.

After a successful installer exit, the wrapper performs read-only local verification only:

- `coloring-pages-admin-publish.service` is active;
- `GET http://127.0.0.1:8765/` succeeds;
- `GET /api/catalog` has a valid count/list/SHA-256 model;
- `GET /api/archive` has a valid count/list/catalog-hash model;
- `GET /api/activity` has a valid bounded count/list model.

Any failure after the installer starts is terminal for that attempt: no automatic retry, rollback, cleanup, second restart or alternate execution path.

Source merge never runs this wrapper. A later SSH apply still requires separate exact owner LIVE authorization for the ADMIN install/restart target.

## LIVE gates

Source merge does not install, start, route or expose this service. Installation or a UI-only update requires a separate exact owner authorization for the reviewed installer mode. The canonical external ADMIN hostname is `admin.ausmalwiese.de`. Creating its Tunnel/DNS route and exact-owner Cloudflare Access application/policy remains a separate owner gate.

## Latvian font coverage

The admin keeps the public site's Baloo 2 and Nunito variable families. Latin
Extended faces supplement the original Latin subsets, with explicit Unicode
ranges so Latvian accented letters use the same family and weight.

Both additional WOFF2 files come from the same Fontsource revision as the public
site's Latin files:
`fontsource/font-files@c3f4e3e5a664d2c3002e800050ce809a790d7281`.

| Family | Upstream path under `fonts/variable/` | SHA-256 |
| --- | --- | --- |
| Baloo 2 | `baloo-2/files/baloo-2-latin-ext-wght-normal.woff2` | `dfd52ee2e67ff597c9a47238d59adcee2b27d8adf9245e2d53a46dd73db99dde` |
| Nunito | `nunito/files/nunito-latin-ext-wght-normal.woff2` | `2c8d792869818ecb253a46bc3c63c7013df7aac2f69291c3c85e5cdc94160960` |

Upstream licenses are the SIL Open Font License 1.1 in each family's
`LICENSE` file at that revision. Assets are not bundled in this repository;
the installer downloads exact pinned bytes and verifies both hashes before
installing any source. Browsers load all fonts from the admin origin; CSP is
unchanged.

The first rollout needs the existing separately authorized **full** installer,
because it adds two files and two allowlisted backend routes. `ui-only` fails
before replacing HTML unless the extended files and served hashes already
match. Full mode verifies all four font responses after readiness. The deploy
wrapper budget is 90 seconds to accommodate the two additional bounded downloads.
Source merge alone does not deploy this change.



## Native analytics in the admin shell (#1190)

The protected admin UI now includes `#stats` (Statistics) and `#traffic`
(Traffic) alongside the existing routes. Every screen uses the same header,
English text and self-hosted Latin/Latin Extended fonts. The root reserves a
stable scrollbar gutter, with an always-visible scrollbar fallback, so the empty
archive does not shift navigation relative to the longer catalog.

The native dashboards preserve engagement/QR counters, Dortmund campaign funnel,
Popular/Trending, traffic/views, Instagram 7/30-day attribution, crawler summaries,
and searchable/sortable page tables with 20-row pagination. Data is loaded only
when opening an analytics route; Refresh obtains a new snapshot. Public page
links open separately, keeping the admin route available. Missing capabilities
show a dash. Failed core reads hide the old snapshot; optional campaign/traffic
failures keep available counters and explicitly mark unavailable data.

### Fixed read-only adapter

The existing admin service reads only these exact upstream aggregate endpoints
on `https://ausmalwiese.de`, using the descriptive `Ausmalwiese-Admin/1.0` agent:

| Admin endpoint | Upstream |
| --- | --- |
| `/api/analytics/overview` | `/api/stats/overview` |
| `/api/analytics/traffic?days=7` | `/api/stats/traffic?days=7` |
| `/api/analytics/campaigns?days=7` | `/api/stats/campaigns?days=7` |
| `/api/analytics/campaigns?days=30` | `/api/stats/campaigns?days=30` |

No arbitrary query, URL, method, incoming credential or cookie is forwarded.
Redirects are refused; each upstream read has a 10-second socket timeout and a
4 MiB response ceiling. Only successful JSON with the expected top-level shape
is returned. Errors are sanitized to a 502 response, and admin responses remain
`no-store`. Browser reads time out after 15 seconds. The CSP remains same-origin
for scripts and API connections. There is no analytics database or tracking
write in the admin application, and no Worker/D1, Access, DNS or Tunnel change.
Existing Access protection for the admin host remains the deployment boundary.
Existing public dashboard URLs remain compatible.

UI and metric semantics were adapted from `rozkalnsandris/coloring-pages` at
`a910b39a7a8617c1589069a12b0c7c2243b26543` (`stats.html`, `traffic.html`,
`js/stats-admin.js`, `js/traffic-admin.js`, `css/app.css`). The visitor-tracking
client `js/stats.js` is deliberately not included.

### Rollout and verification

The first release of this integration requires the existing **full admin
installer**, including the backend update and its single service restart, under
separate exact owner LIVE authorization. `ui-only` refuses an old backend before
writing HTML by checking `/api/analytics/capabilities` version 1/read-only true.
A source merge does not perform this rollout.

After an authorized deployment, verify the exact installed HTML/backend source,
service health, capabilities and all four read-only endpoints, then open both
analytics hash routes in the authenticated browser. Compare catalog/archive
header coordinates and desktop/mobile navigation. Do not change Access policy or
copy credentials if an upstream read is unavailable; surface the bounded error
and preserve the existing protection.

Offline validation: `python3 tests/test-coloring-pages-admin-publish-v1.py`
(includes both Node behavioral suites). Tests cover fixed request destinations,
query rejection, redirect refusal, size/schema/error bounds, lazy/deep navigation,
dirty-edit guards, search/pagination, missing capabilities, text-only rendering
of untrusted labels, and stale-data hiding after a failed refresh.


### English admin interface

The owner requested English for the entire combined admin panel, including
Statistics and Traffic. All navigation, headings, controls, help text, empty and
error states, progress labels, confirmation dialogs, accessibility labels and
browser titles use English. Dates and aggregate numbers use `en-GB`; the page
language is `en`. Catalog titles and other owner-entered content retain their
original language. Existing Latin Extended font support remains available for
those titles. Restore and Refresh remain distinct actions; the exact `DELETE`
confirmation and all existing mutation guards remain unchanged.

## Compact category/topic manager pattern (2026-10-31)

**Canonical shipped reference:** `RPi5_main#1293` squash-merged into
`main@860318022e71f2aee6bbec583785200fe016730d`, protected UI
`ops/admin/coloring-pages/index.html` and `#categories`. The RPi5 owner
confirmed `ADMIN_CATEGORIES_COMPACT_UI=PASS` and Opera verified six semantic
list rows plus the collapsed `Add category` disclosure. This is the preferred
native management layout for small/medium taxonomies, including Topics.

### Visual, interaction and accessibility rules

- **One constrained, quiet panel**, not the image-card `catalog-grid`. Use
  `categories-shell` (max-width 940px), compact heading, short instruction and
  an accessible `role="status"` state line.
- **Semantic list, one topic/category per row:** `ul/li`, readable label,
  immutable slug in muted secondary text, compact assigned catalog/archive
  counts, and short row-scoped buttons with a unique accessible name (for
  example `Rename Tiere` or `Edit Weihnachten`). No decorative thumbnails.
- **Progressive disclosure:** a collapsed native `details/summary` for
  `Add category` or `Add topic` with explicitly labeled inputs. When editing
  a Topic with multiple fields, use one accessible row-scoped editor/dialog
  opened on demand, not full forms repeated in every row.
- **Small screens:** the name stays primary, counts wrap beneath it and action
  controls remain reachable. Preserve visible keyboard focus, feedback,
  disabled-in-use actions and no horizontal overflow. Avoid a data table when
  the narrow screen has too few columns to remain readable.
- **State safety:** initial loading, unavailable/disabled registry, stale
  `If-Match` and failed writes display a clear message. Don't show enabled
  editing controls when the managed backend is unavailable. Keep a visible
  Refresh control and clear a successful Add form.
- **Existing code is the source of truth:** reuse current `categories-panel`,
  `categories-list`, `category-row`, `category-buttons`,
  `categories-add` and tested JavaScript behavior rather than adding an
  unrelated framework or another large card grid. Ensure original Categories
  flow and Add pages/Catalog selectors remain intact.

### Topics-specific data and security boundary

`Topics` currently uses image-local `metadata/topics.json`
(`rozkalns.coloring-pages.topics.v1`) containing `id`, `label`, `icon`,
`kind` and for seasonal topics `active_from`/`active_to`, plus
`legacy_terms`. The importer uses the image-local allowed topic IDs and
kind. Consequently **a UI-only Topics mutation is unsafe** even if it looks
like the compact Categories manager.

Delivery sequence:

1. `coloring-pages#438`: a shared versioned managed Topics v2 registry
   served publicly with exact immutable importer verification. Preserve all
   original topic IDs, kind/date/icon/keyword semantics and compatibility.
2. `RPi5_main#1294`: protected `#topics` editor using this compact pattern;
   show label, slug, kind, icon and usage counts, with collapsible Add and
   bounded Edit controls. Reuse same-origin CSRF, strong `If-Match`, fixed
   allowlisted mutations, shared publishing lock and referenced-topic delete
   refusal; `kind` changes cannot silently invalidate existing pages.
3. After separate owner-authorized merge and **LIVE evidence** for the shared
   runtime/importer, enable the ADMIN Topics mutation API through the guarded
   full installer (backend changes require restart). Verify synchronized
   Add pages and Catalog/Edit pickers. Never infer LIVE from GitHub alone.

**Gates:** This documentation and a future source PR do not authorize
creation, modification or deletion of LIVE topics, registry seeding/migration,
content/media changes, importer redeploy, service restart, Access/permissions
or any merge. Owner authorizations remain separate and exact.

References: `RPi5_main#1291` (Categories API), `RPi5_main#1293` (compact
UI), `RPi5_main#1294` (Topics management), `coloring-pages#438`
(public/importer prerequisite), W3C HTML native list/details and WCAG 2.2
focus/target guidance.

## Managed Topics v2 (#1294) — source-only

The protected ADMIN now has a compact accessible `#topics` list, one native collapsed Add form, a single Edit dialog and disabled-on-unavailable controls. `GET /api/topics/manage` provides full canonical revision/metadata, live/catalog/archive counts and strong SHA-256 ETag. `POST /api/topics/manage` allows exactly create/update/delete; token, exact Origin/Fetch Metadata, fixed path, immutable IDs, strict schema, shared publication lock, strong `If-Match` (stale 412), no active/queued jobs and referenced-topic delete/kind-change refusal. A staged write is fsync'd and atomically replaced with verification; after the first mutation any error is terminal without retry, rollback or cleanup.

The only canonical registry is `/srv/coloring-pages-content/public/topics.json`. Admin checks exact managed v2 bytes against public `/topics.json` and a **pinned networkless immutable importer** with `--topics-sha256` and the same mounted registry, no image-local fallback. Legacy public v1 topics remain read-compatible but cannot activate the editor. Any Topics edit reloads Add pages and Catalog/Edit pickers. Every v2 import passes the expected SHA even without a chosen topic.

**Activation gate:** `coloring-pages#438` / PR #439 must be separately merged and LIVE-proven with exact registry seed, public mount and pinned importer **before** the protected ADMIN backend can be activated through a separately owner-authorized *full* installer/restart. This PR does not authorize merge, LIVE, registry seeding, image repin or host mutations. References: MDN HTTP If-Match/412, OWASP CSRF prevention and native details/summary.

## Topics v2 immutable importer source pin — follow-up to #1294

Public `coloring-pages` PR #439 was merged as `0930f938f957e29c8d6597acbf2b49e0dba37eda` and the owner verified the LIVE `topics.v2` endpoint (`revision=1`, 21 topics), but this does not prove a protected ADMIN deployment. The reviewed image produced by [GitHub Actions run 41234648027](https://github.com/rozkalnsandris/coloring-pages/actions/runs/41234648027) is `ghcr.io/rozkalnsandris/coloring-pages@sha256:d5546fac6922c3b01645f59d8c7d0658cbbcbe1a4eac3ccdd629621da863777c`. ADMIN and Drive ingest source now pin that same immutable identity.

Before any restart/import, independently verify the image can read the same mounted canonical `topics.json`, and its CLI offers `--topics-sha256` / `--additional-topic`. PUBLIC production does not grant operator or ADMIN installation authority. Bridge and ADMIN publication were owner-held during the cutover; they must remain held until separate exact LIVE authorizations for the operator installation, guarded full ADMIN install/restart and explicit release of the hold. Source PR merge is not any of those authorizations.

## Combined Categories and Topics management — issue #1299 (source-only)

The ADMIN top navigation has a single **Categories** entry. Its `#categories` page shows
compact category rows and Add category first, followed directly by compact **Topics**
rows, Add topic and the existing Edit dialog. The page has one shared **Refresh all**
control, which reads both independent protected registry snapshots. A legacy
`#topics` bookmark redirects to `#categories` and focuses the Topics heading.

Categories and Topics are different canonical registries, **not** a parent-child
schema. Seasonal topics can be selected with the `jahreszeiten` category and
evergreen topics with other category kinds. The existing protected APIs, strong
ETag/If-Match, CSRF, referenced-item deletion guards, publication lock, and
Add pages/Catalog topic/category picker synchronization remain unchanged.

UI-only source work: no backend or registry mutation, no merge or LIVE implied.
A separately owner-authorized, exact-head **ui-only** ADMIN installation is required
after merge; no service restart is needed for that reviewed mode. Native
`<details>/<summary>` remains used for compact Add forms and the Topics Edit
`<dialog>` retains keyboard focus handling. References:
[MDN details](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/details),
[WAI-ARIA APG accordion](https://www.w3.org/WAI/ARIA/apg/patterns/accordion/).

## Historical category-specific Topic usage — #1301 (superseded by #1305 for management)

The combined protected ADMIN Category list progressively discloses **actual used
Topics** directly beneath each category. Open the native `details/summary` row
to view per-category catalog/archive page counts and the existing guarded Topic
Edit/Delete actions. Topics can appear under several categories because
catalog pages may have multiple `categories[]` and `topics[]`. This is a
**read-only view derived from actual page metadata**, not a new category→topic
assignment schema. Topic kind/compatibility alone does not infer membership.

The shared Refresh all reads managed Categories, managed Topics, protected
`/api/catalog` and `/api/archive`. Hash-mismatched or unavailable catalog
or archive snapshots prevent grouped display, and all Topics remain accessible
in the Other Topics list instead of showing misleading mappings. Topic IDs
without any mapped catalog/archive use also remain manageable in that list.
Counts deduplicate repeated IDs within each page and preserve archived
references. Expanded category state persists after refresh. Existing Add Topic,
strong If-Match, CSRF, deletion locks, page publishing and selector wiring
remain untouched; no backend or LIVE change is authorized.

References: [MDN native details](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/details),
[GOV.UK accordion guidance](https://design-system.service.gov.uk/components/accordion/).

## Historical compact topic disclosures — #1303 (superseded by #1305 for management)

Category rows with zero catalog/archive-used Topics display plain, noninteractive
“No topics used in pages.” text; only rows with genuine used Topics expose a
native `details/summary` accordion. The Topics manager places unmatched Topics
inside one initially collapsed, keyboard-accessible disclosure, reporting its
current count. It says “Unused topics” only when global catalog/archive counts
also show no references; otherwise it says “Other topics”. Add Topic stays
outside the disclosure, and Edit/Delete retain their existing global guards.

The shared Refresh all keeps disclosure open states. If catalog/archive usage
is unavailable or invalid, the group counts are not fabricated, an error is
visible, and the complete topic list is explicitly opened for management.
No category/topic ownership mapping is inferred from compatibility, and no
registry, API or LIVE behavior is changed by this source-only update.

## Persistent Category ↔ Topic associations — issue #1305 (source-only, LIVE gated)

The protected ADMIN relationship registry is intentionally **separate** from
public canonical \`categories.v2\` and \`topics.v2\`, and is stored privately at
\`/srv/coloring-pages-content/state/admin-publish/category-topic-links.json\`
(\`0600\`, owner \`andris\`). It uses exactly:
\`{"schema":"rozkalns.rpi5-main.category-topic-links.v1","revision":1,"links":[]}\`
with canonical UTF-8 JSON (\`ensure_ascii=False\`, 2-space indent, trailing newline).
Links are sorted lexicographically by \`(category, topic)\`, unique and validated
against both current published registries; seasonal topics belong only to
\`jahreszeiten\`, evergreen topics only to nonseasonal Categories. A topic may
be linked to multiple Categories. Empty links are valid; missing links are not.

**Owner-gated seed:** no code path creates this file on GET or POST. A future
exact owner LIVE authorization must approve a one-time seed and installed
backend rollout; never seed from catalog/archive usage. Do not seed, apply
migration, overwrite or modify file permissions as a consequence of source
merge. Verify the canonical SHA-256, owner, mode, no hardlinks or symlinks,
directory and service state before any mutation; first mutation consumes
authorization. Error/drift/partial staging is STOP, no retry/rollback/cleanup.

The guarded same-origin \`/api/category-topics/manage\` exposes enabled/read-only
\`revision\`, \`links\`, SHA-256 validator and current category/topic hashes.
Mutating one \`link\` or \`unlink\` requires same-origin, marker, CSRF,
strong \`If-Match\`, exact two taxonomy digests, shared publishing lock,
no active/queued jobs, a seeded valid file and an atomic single-file write.
This registry **does not modify page metadata**. Global category/topic deletion
is blocked while referenced by the registry; unlinking never deletes a Topic.

Publication creation and the import worker pin exact relationship SHA to
avoid a link changing while jobs are queued. Catalog edits can retain unchanged
legacy Topics on the same category memberships without silently discarding
them; changed memberships/topic selections must conform. A missing or invalid
registry disables new writes while existing read-only views continue working.

**Unified UI:** the Categories disclosure lists explicitly assigned Topics, including
those with zero page usage; catalog/archive counts are separate read-only metrics.
Each category has an explicit `+ Link topic` picker and per-link `Unlink`, which
never deletes the global Topic. The compact collapsed `Unlinked topics` list
contains only globally unassigned Topics, where Edit/Delete actions remain
subject to reference/lock checks. `Add topic` remains in this same screen.
Assignments are not inferred from imported content, taxonomy `kind`, or
existing archive records. Linked Topics may appear under more than one category.

**Add pages and Catalog/Edit:** choose ordered Categories first (the first
is primary); each selected category contributes only its explicitly linked
compatible Topics, with cross-category deduplication and optional ordered
Topic multi-select. When a Category is removed, previously chosen Topics
remain visible; invalid selections block publishing/saving instead of being
silently dropped. Existing Catalog/Edit entries whose valid Topics are no
longer linked retain them with a legacy/unlinked label only while the original
category memberships are unchanged. Changing categories requires deliberate
Topic correction. New writes cannot bypass backend link verification.

**Source installer preflight:** `ui-only` must verify the installed
`GET /api/category-topics/manage` API exists (enabled or disabled) before
replacing HTML; it cannot be used to install this frontend against the old
backend. `full` requires the *already owner-seeded* canonical private
`category-topic-links.json` with safe single-link owner/mode, size and
deterministic schema/ordering checks **before** the first installer mutation.
It neither creates nor repairs any associations. Runtime validates the
taxonomies, link compatibility and exact digests; the owner must separately
approve exact seed and full installer/service restart. Missing/unsafe seed
is a preflight STOP, not a reason to auto-create it.

**Rollout gate:** this source change modifies the ADMIN backend and therefore
requires an owner-authorized full ADMIN installer/service restart (not UI-only),
plus separately authorized private registry creation. It **does not authorize**
either LIVE action, manual seed, service restart, public content rewrite, or
changes to \`rozkalnsandris/coloring-pages\`. Current statuses are evidenced
only by current GitHub CI and later independent LIVE verification.

Design references: https://wordpress.org/documentation/article/taxonomies/ ,
https://design-system.service.gov.uk/components/checkboxes/ ,
https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/ .

## Single-card Categories & Topics UX — #1314 (source-only)

The unified Categories & Topics page contains **one** category-first management
card. Expand any Category to view, edit, explicitly link or unlink its Topics;
an empty Category announces "No linked topics — open to link" rather than
suggesting the global Topic registry is empty. The existing `+ Link topic`
picker is only an explicit operation inside the expanded Category.

Below the Category rows and Add category disclosure, a subordinate **Topic
tools** section in that same card contains the independently reported Topic
registry revision, the compact native `Unlinked topics (N)` disclosure and
`Add topic`. A Topic listed there is globally unassigned, **not** necessarily
unused in existing pages. The `#topics` bookmark still redirects to
`#categories` and focuses the retained `managedTopicsHeading` target.
Native `details/summary`, keyboard focus and narrow-screen layout remain
available. Existing Add pages/Catalog/Edit multi-category Topic filtering and
legacy/unlinked validation are unchanged.

This is a layout, copy and accessibility refinement; it does not change the
private association registry, guarded API, taxonomies, page metadata, backend,
or content. No automatic Category–Topic links are inferred from usage. UI-only
deployment is **separately owner-gated**, requires the installed protected
Category–Topic API preflight, and must not be treated as authorized by source
merge. The source regression suite asserts a single card, hierarchy and empty
Category wording, while preserving protected link, Add pages and Catalog/Edit
behavior.

## Progressive Categories & Topics loading — #1318 (source-only)

The category-first manager renders once the protected Category registry, Topic
registry and explicit Category↔Topic assignment snapshots have been read. These
three read-only requests are started concurrently; rendering and link actions
do not await the optional catalog/archive page-usage aggregation.

While the optional `/api/catalog` + `/api/archive` verified pair is pending,
per-linked-Topic usage cells explicitly say `Page usage loading…` and the
status announces loading. The managed Category counts continue to come from
their own validated manager snapshot. On success, linked-Topic counts are
updated *in place*, preserving open disclosures, keyboard focus, Topic selectors,
and any unsaved UI state. Invalid, stale or unavailable analytics show
`Usage unavailable`; zeros are not fabricated. A generation guard prevents
older in-flight usage results from overwriting newer refreshes, and manager
refreshes are serialized to avoid stale protected snapshot replacement.

This optimization changes no registry, API, category/topic association, page
metadata, publishing lock or backend enforcement. Topic linking remains an
explicit authenticated single operation: expand a Category, select a compatible
existing Topic, and press `+ Link topic`. Seasonal Topics may link only under
`jahreszeiten`; evergreen Topics only under other Categories. Historic topic
usage does not auto-create links. The offline regression defers catalog usage
and checks that links are already usable, then verifies in-place count updates,
late stale errors and unchanged fail-closed edit behavior.

**Source-only delivery**: no HTML file is installed to the RPi5 by merge. A
separate exact owner-authorized UI-only installer operation is required for
LIVE and must pass its existing backend/API and service preflight.


## Bounded immutable-importer management probes — #1320 (source-only)

Read-only measurement of the existing loopback ADMIN endpoints on RPi5
(2026-11-01, GitHub and host source at
`d4b5022607bb1241c32a4588c88db30bf396a4aa`):

| Endpoint (HTTP 200) | Three observed sequential GET total times |
|---|---|
| `/api/categories/manage` | 2.830 s; 2.504 s; 1.703 s |
| `/api/topics/manage` | 2.270 s; 1.718 s; 1.957 s |
| `/api/category-topics/manage` | 0.339 s; 0.313 s; 0.346 s |

These are *server-local total request times*, not cold-browser paint metrics,
and are not proof of a guaranteed production speedup. The source shows that
each category/topic management response invokes two separate immutable-importer
Docker checks sequentially: a pinned importer `--help` capability test and a
pinned `/usr/bin/python3` validator against the registry digest.

The #1320 change **does not cache** a capability decision. It schedules the
two already-existing immutable-image read-only Docker probes concurrently using
a process-wide `ThreadPoolExecutor(max_workers=2)`. This caps in-flight
capability probes to two across concurrent manager requests. Both subprocess
results remain required for success, with the same pinned `IMAGE`, hardening
options (`--pull=never --network none --read-only --cap-drop ALL`,
`no-new-privileges`, nonroot user), 30-second per-probe timeout, exit-status
and capability/digest stdout checks. Each request still reads and validates
the current registry and public taxonomy; the exact digest, ETag and mutation
preconditions remain unchanged. On subprocess failure/timeout or digest
mismatch the management capability fails closed. A registry change or image
identity change automatically gets **new checks on the next request**, because
no positive result survives between requests.

Offline source regressions use mocked immutable-container results to prove
that both checks overlap, run again for subsequent warm reads and a changed
image identity, reject stale digests/missing flags/nonzero exit/timeout, and
keep global concurrent probe pressure at two under overlapping requests.
No real production registry, Docker daemon or service is mutated in these tests.

Any observed LIVE improvement must be established **after** a separately
authorized deployment, with fresh bounded per-endpoint timings. A source-only
merge is not authorization to replace the running backend, restart the ADMIN
service or change containers. No retry, rollback, cleanup, registry write,
secrets or production mutation is authorized by #1320.


## One-container, two-check manager preflight — #1323 (source-only)

### Baseline and stage attribution

After #1320's approved LIVE source update, bounded loopback RPi5 HTTP GET samples
(2026-11-01, current installed source `ad8e9cac9d0d83ca9b6a9578510c10e0a00ee819`)
remained slow: `/api/categories/manage` 2.073 and 1.786 s,
`/api/topics/manage` 1.567 and 1.212 s, while
`/api/category-topics/manage` was 0.534 and 0.338 s, and the full
`/api/catalog` returned in 0.007–0.008 s. Two concurrent Category+Topic
GET cycles took 2.246 and 1.992 seconds wall time. Each response was
HTTP 200. These are **request totals**, not browser paint or individual
Docker-step measurements. No real Docker profiler was run, since the source
issue does not authorize executing Docker against LIVE.

The source manager path consists of distinct stages: (1) canonical
registry read and SHA validation, (2) catalog/archive membership counting,
(3) public taxonomy registry revision/digest check and (4) pinned importer
`--help` flag and exact mounted registry `validate` probe. The count and
taxonomy stages are still performed on each GET. Prior #1320 parallelized
stage (4)'s two Docker container launches, but left **two** immutable
container start-ups per manager request. This change reduces the count
to **one** launch; the two original checks still run independently
*inside* that same pinned container using the existing executable paths.

### Fail-closed one-container contract

Each manager GET schedules **one** `docker run`, process-wide bounded by
`ThreadPoolExecutor(max_workers=2)`. The invocation preserves the same
pinned `IMAGE` digest, `--pull=never`, `--network none`, `--read-only`,
`--tmpfs`, non-root `--user`, `--cap-drop ALL`,
`--security-opt no-new-privileges:true`, and bound shared-content
mount. The immutable image's existing `/usr/bin/python3` entrypoint runs
a fixed, reviewed Python `-c` script (no user input or shell command).
It separately executes the original importer `--help` and Python
category/topic registry `validate --registry` commands with individual
30-second timeouts and captured, structured stdout/return codes.

The host accepts a response **only** if the single container exit code is
zero, its output is bounded to 65,536 bytes, its JSON schema and the
two independent check results are exact, BOTH check exit codes are zero,
the expected importer flags appear, and `sha256=<current_registry_sha256>`
appears as its own validator token. Every malformed result, stale digest,
timeout or Docker failure returns disabled management capability. The
outer container has a 65-second bound (two sequential 30-second inner
commands plus container overhead). No fallback, retry, positive cache,
new route, token, registry write or permission change was introduced.
The next GET always reads current registry/taxonomy and runs one new pinned
container even when the prior GET succeeded; changes to the validated
registry or pinned image therefore cannot reuse an old result.

The offline CI regressions execute the same inline check script with
mocked subprocess responses (never a host Docker invocation), assert the
two real child command shapes and hardening flags, warm and changed-image
checks, fresh registry SHA on each request, missing flags, malformed JSON,
non-zero exits, validator timeout, and a two-container maximum under
six concurrent reads. The deterministic startup-count model changes from
**two** separate `docker run` calls to **one** per manager GET; it does
not assert an unmeasured millisecond improvement or replace a production
profile. The existing exact registry, ETag, CSRF, locks, interrupted-stage
and old/legacy manager behavior remain unchanged.

**Source-only, no LIVE permission:** #1323's merged source does not
authorize backend installation, service restart, runtime Docker command
or migration. A separately owner-authorized exact LIVE operation and
bounded before/after request timings are required before claiming a
measured production speedup.


## Early read-only Categories & Topics — #1327 (source-only)

The unified Categories & Topics manager previously waited for **both** slow
guarded `/api/categories/manage` and `/api/topics/manage` requests before
painting category and topic groupings. These fresh immutable importer checks are
still mandatory before accepting any edit and must not be cached or skipped.

The existing `/api/categories` response is already loaded for Add pages and
contains canonical category/topic names and Topic seasonal/evergreen kinds.
The protected `/api/category-topics/manage` endpoint verifies and returns
only explicit saved links; links are never inferred from catalog usage.
The UI now displays this **read-only** taxonomy and saved-linked-topic
disclosure view as soon as those reads are available, while the two protected
management GETs remain pending. The preview has no create, rename, delete, edit,
link or unlink controls, no fabricated page counts, and uses native
`<details><summary>` disclosures. When links are unavailable, the preview
still shows canonical public names but **does not guess assignments**.

The full preexisting manager forms and linked-topic controls remain under a
natively `hidden` wrapper throughout the verification phase. Even if one
guarded manager GET returns early, all protected write handlers additionally
reject mutations until **both** responses succeed and their category/topic
registry SHA-256 values match those returned by the protected links snapshot.
The exact existing `If-Match`, CSRF/admin marker, locks, seasonal Topic rules
and backend security checks stay unchanged. A failed or stale capability check
keeps the section read-only; the user can refresh again. The existing
generation barrier prevents older manager responses from revealing a stale
edit view. Open category disclosures and unsaved form field values survive the
transition from preview to verified controls.

The offline navigation regression delays both guarded management GETs,
checks that public categories and explicit links appear first with no enabled
mutations, then releases the responses and verifies digest-gated controls,
expanded-state and form preservation. It also checks digest mismatch and a
disabled manager fail closed. Optional catalog/archive usage aggregation stays
deferred and never blocks the first read-only paint.

Accessibility: use native `hidden` on unverified action containers (rather
than `aria-disabled` alone, which does not suppress event handlers), use
native keyboard-operable `<details>/<summary>`, and keep neutral status
text. See [MDN aria-disabled](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Attributes/aria-disabled)
and [W3C disclosure pattern](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/).

**Performance claim boundary:** after #1324's owner-authorized LIVE backend
install, the server-local warm GET medians were ~0.99s for Categories and
Topics and ~0.31s for explicit links. These are not first-paint browser
metrics; this UI change aims to improve *perceived availability* of read-only
content, without changing the server's protected GET latency.

**Source-only:** this PR does not authorize installation of the ADMIN HTML,
backend changes, service restart, host Docker commands, registry mutation or
LIVE testing beyond existing approved read-only surfaces. A separate precise
owner LIVE authorization is required before any deployment.


## #1332 — Category-first Topic creation and reviewed 21-link mapping plan (source-only)

The ADMIN Categories & Topics screen now has **one Category-first action flow**:
expand a Category and choose **+ Link existing topic** or **+ Create topic**.
Create opens the existing Topic form in the same management card, preselecting
`seasonal` only for `jahreszeiten` and `evergreen` for nonseasonal
Categories when that form has no existing draft. It preserves unsaved input,
opens the native disclosure, and moves keyboard focus to its summary. The new
Topic is **not linked by creation**; it appears in the collapsed **Unlinked
topic inventory** until the owner separately selects and confirms its link.
No automatic second API POST, no guessed category inference, and no two-file
transaction. Existing exact If-Match, CSRF, protected registry checks, shared
publishing lock, and Add pages/Catalog/Edit legacy safeguards are preserved.
The global inventory remains present for finding and editing unlinked Topics.

### Frozen exact 21-link candidate (not applied)

A pre-existing empty registry remains valid. The reviewed source operator
`scripts/ausmalwiese-category-topic-links-bulk-v1.py` encodes the following
*proposal*, which has **not** been approved for LIVE use:

| Category | Proposed existing Topic IDs |
| --- | --- |
| `jahreszeiten` | `winter`, `fasching`, `fruehling`, `ostern`, `muttertag`, `sommer`, `halloween`, `herbst`, `sankt-martin`, `advent`, `nikolaus`, `weihnachten` |
| `tiere` | `dinosaurier`, `bauernhof`, `meerestiere` |
| `lernen` | `obst`, `gemuese`, `weltraum`, `blumen`, `sport` |
| `figuren` | `einhoerner` |
| `fahrzeuge`, `alphabet` | no links in this candidate |

The operator's **default is no execution**: only `--plan` prints an inert,
sorted, canonical 21-pair plan and its prospective output SHA-256; it
does not access RPi5 runtime, the registry or any network. The private
`category-topic-links.json` schema remains exactly
`rozkalns.rpi5-main.category-topic-links.v1`: on *separately authorized*
apply, revision 1 with `links: []` would become revision 2 with exactly 21
sorted unique pairs. No public category/topic IDs, archive entries or
catalog page metadata are modified.

**Separate LIVE owner authorization required**, naming exact host `rpi5`,
source main SHA, reviewed operator Git blob, file target
`/srv/coloring-pages-content/state/admin-publish/category-topic-links.json`,
existing registry SHA-256
`fa0f5200058f6e67e138385fcadb244283539bfb7295e74d1187d2f792b4501c`,
category SHA-256
`fe76364e6245b772d21fb080d982dcbb90de420dd2f2a1056c7a1248d7cab635`,
topic SHA-256
`a13d970821e96e86ae8a574417610ae2239178c363bbf83c014c7d8b61d1201a`,
the exact **plan output SHA** printed by a fresh `--plan`, and precisely
`ONE_ATOMIC_21_LINK_REGISTRY_REPLACE` without restart or registry
permission changes. This PR does **not** approve that mutation; a successful
source merge does **not** deploy the ADMIN HTML or apply any link.

Before the first stage-file creation, the operator checks the exact clean
Git HEAD/branch/origin and its own Git blob; unprivileged `andris`
identity, fixed target path, regular single-link `0600` ownership, no
symlinks, exact empty revision-1 bytes and SHA, absent abandoned staging
files; held nonblocking shared publishing lock; no queued/running jobs;
and canonical current Category/Topic IDs, kinds and SHA digests from
protected same-origin APIs. It refuses mismatches instead of inferring,
repairing or overwriting. After successful preflight, the **single**
operation stages 21 links, fsyncs, performs exactly **one** atomic
`os.replace` and fsyncs the directory; read-back verifies bytes,
ownership and mode. The first stage-file creation consumes the one-time
authority. Any error or drift means **STOP** without retry, rollback,
cleanup, service restart or alternate mutation. Do not execute `--apply`
without the new owner LIVE authorization and a fresh exact-state preflight.

Offline regressions exercise deterministic all-21 serialization and SHA,
seasonal compatibility, rejection of missing/duplicate/malformed IDs,
mode/hardlink/symlink guards, interrupted staging, simulated single
replacement and retained failure evidence, plus the existing category
management UI tests (including explicit create without silent linking).

Accessibility basis: [W3C disclosure pattern](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/)
and [GOV.UK checkboxes](https://design-system.service.gov.uk/components/checkboxes/);
native details/summary and grouped Category controls are used rather
than a new custom ARIA tree or implicit selected associations.

## Remaining Topic coverage — #1437 (source-only)

After the completed #1395/#1396 review and catalog apply, the exact LIVE baseline is 477 unique published IDs with 86 rows still intentionally deferred without a Topic (35 alphabet, 40 figures, 8 learning, 2 vehicles, 1 seasonal misclassification). Issue #1437 freezes a second reviewed pass that assigns meaningful subject Topics to those 86 rows and preserves all other reviewed memberships.

The reviewed source inputs are `ops/admin/coloring-pages/taxonomy-apply-1437-v1.json` and `ops/admin/coloring-pages/classification-apply-1437-v1.json`. They bind the pre-change catalog SHA `fa8b8efa50e65a37bfce27379c96f03c04c7a8c2f0fa48944fa9adccf80812e7`, taxonomy revisions 2/2/3, the exact current registry hashes, and all 477 catalog IDs. The classification manifest changes exactly 86 rows and requires a non-empty meaningful Topic for every approved row. It does not introduce task/format Topics such as Zuordnen, Ausschneiden/Kleben or Malen nach Zahlen.

The taxonomy pass adds `orte` plus 12 evergreen subject Topics and 16 explicit links. The existing taxonomy operator remains the only registry mutation path; #1437 only relaxes its former "link must involve a newly-created taxonomy object" restriction so an exact reviewed link between two already-existing IDs (specifically `fahrzeuge↔bauernhof`) can be added under the same hash/revision/lock/job/manifest gates. Duplicate, unknown and seasonal-incompatible links remain rejected.

The planned post-taxonomy hashes are Category `01b7f951152c9bcd6ce27a8a29390f2c09025d587d8b7a08476fc1acf96d5468`, Topic `67c28647b3e2417e505326e89abb167469f55556c162350c32dc8fc17cbada1f`, links `9e4b03fa1567fe56112d27a0bb59fe1d9c2f73cfc2b4dae41a89df61cd7c3109`, revisions 3/3/4. The reviewed classification manifest logical SHA is `6009c1d8e6798cf3387af2d6f20fcf1dd4f347ea629bc89cb7d1f16d118e08d7`; it preserves 477/477 unique IDs and targets 86→0 no-Topic coverage. The generic church ID `4683994` is corrected from `jahreszeiten` to `orte/gebaeude`.

Source merge does not stage runtime manifests and does not authorize taxonomy or catalog mutation. Future LIVE execution must separately revalidate exact source, catalog/taxonomy hashes/revisions, lock/jobs/staging state and then use the existing one-shot taxonomy and catalog operators under fresh owner authorizations. Taxonomy apply must complete and verify before the catalog classification manifest becomes eligible.

## Public Category↔Topic projection (#1464)

The private canonical Category↔Topic registry remains under the protected ADMIN state tree. A deterministic, public-safe projection is defined at `/category-topics.json` with exact Category/Topic/link SHA and revision bindings. Protected Category, Topic and link mutations require the current projection to match before mutation and update it inside the same fail-closed transaction.

Read-only requests never seed or repair the public file. Initial materialization uses the fixed-target source operator `scripts/ausmalwiese_category_topic_public_projection_v1.py` and remains separately LIVE/owner-gated. Full schema, consumer validation and rollout order: `docs/AUSMALWIESE_CATEGORY_TOPIC_PUBLIC_PROJECTION_1464.md`.

## Ordered activity previews in Catalog and Edit (#1637)

The protected catalog projection includes only ordered `pages[].preview` paths for canonical 2–12-page activities (same seven-digit ID and exact consecutive indexed preview/print paths). It leaves legacy single-page entries unchanged. Malformed activity metadata yields `activity_preview_error: true`, never an inferred cover-only activity. Catalog shows one card with all ordered lazy-loaded previews and a page count; Edit shows the same ordered previews with page labels, one shared metadata form, and clears stale previews on route changes. Edit/ETag, archive lifecycle, print masters and public catalog schema are unchanged. Responsive grid and image alternatives follow [MDN Grid](https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/CSS_layout/Grids), [MDN img](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/img), and [W3C WAI Images](https://www.w3.org/WAI/tutorials/images/). Deployment requires separately authorized guarded full ADMIN installation and restart because both backend and HTML change. No real publication or browser verification is implied by source tests.

## Individual page replacement (source-only #1639)

Catalog → Edit adds one `Replace page` action to each ordered preview, including exact content-addressed paths. The controls remain disabled on the real server: this source slice has no production replacement adapter, and its fixture backend explicitly refuses `/srv/coloring-pages-content`. No pin, service, public data, lifecycle or permissions change is authorized.

The protected fixture flow uploads exactly one PNG to a server-generated private request, validates PNG structure and size, uses the existing pinned `coloring-pages-print-master prepare` and `validate`, and binds the prepared identity, target activity/page, raw catalogue SHA/strong If-Match, old media/master and registry identities. It displays the old and prepared images and requires explicit exact confirmation. Staging is separate from ordinary ZIP publication. A stale or changed identity returns 412; concurrent or already dispatched requests return 409. Cancel is private before dispatch; retained request evidence is bounded and not deleted automatically. Unresolved preparation/dispatch blocks a new request and is not retried. The API requires existing ADMIN marker/Origin/Fetch Metadata/CSRF checks; private previews are served no-store.

The fixture adapter's snapshot and execution methods are the **unimplemented production trust boundary**. Before enabling the feature, integrate the actual reviewed replacement writer and full committed-history/eligibility checks, durable reservation across the common flock, lifecycle/backup, immutable runtime and sitemap/public verification as specified in coloring-pages `docs/ACTIVITY_REPLACEMENT_LOCK_INTEGRATION_V1.md`. `VERIFIED` must mean public verification, not merely a local writer receipt. Tests inject only a synthetic backend and pinned-tool fixture. They do not prove container/host integration, real publication, A4 decoder execution or deployed browser layout. Real activation and actual media replacement require separate owner authority.
