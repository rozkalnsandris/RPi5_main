# Ausmalwiese sitemap: category landing generator upgrade

**Current source release:** the hreflang sitemap successor (2026-12-23) described in the final section. Earlier release instructions and pins below are historical evidence, not current installed state or commands to execute.

Issue: #1094. Source-only candidate; no standing LIVE permission.

Consumer source is `coloring-pages@43691b7267d2a8185f3466667f0cdf2b380fbe04`.
The required byte-identical generator is Git blob
`5d1d37c32573aa8ac0d91f45b73938638fd183e9`.

The exact installed predecessor observed before this source change is:
- publisher `7b0330f30e27d6fe9c5f3e4fbf81fc6473ade660`;
- generator `49c8ba34cf0a4c4ab100463df9adacc4c6e90c2c`.

The reviewed successor is:
- publisher `4ade38f1225f4c1bc102fda8d5538f9262695d43`;
- generator `5d1d37c32573aa8ac0d91f45b73938638fd183e9`.

The publisher validates exactly eight static canonical URLs before sorted
catalogue detail URLs: home, `/kita`, and the six existing category routes
`/tiere`, `/fahrzeuge`, `/alphabet`, `/lernen`, `/figuren`,
`/jahreszeiten`.

## Exact upgrade contract

`scripts/upgrade-coloring-pages-sitemap-publisher-v1.py` accepts only the
predecessor pair above and only the reviewed successor pair. It uses fixed
installed targets, the existing Drive-ingest advisory lock, root-owned
publisher/generator modes, exact tracked Git blobs and a clean exact-main
checkout.

Both successor files are staged and fsynced before replacement. The generator
is replaced first and the publisher second. This is intentionally **not** a
transactional two-file swap. Python documents `os.replace()` as atomic on
success when source and destination are on the same filesystem, but there is
still an observable mixed-version interval between the two replacements.
Linux `flock` is advisory, so a future LIVE gate must independently quiesce
all catalogue/sitemap writers for the full operation.

References:
- https://docs.python.org/3/library/os.html#os.replace
- https://man7.org/linux/man-pages/man2/flock.2.html

The existing post-publish activation marker may be either absent or present.
If present, the executor requires the exact root-owned `0444` regular file
with bytes `coloring-pages-sitemap-post-publish-v1\n`, preserves it without
modification, and fails closed if its state changes during the upgrade.

The first stage-file creation is the first LIVE mutation. Any later error is
STOP with evidence preserved: no retry, rollback, cleanup, unlink, permission
repair, service restart or alternate path.

## Deliberate predecessor boundaries

The historical first-install-only installer and the Drive-ingest post-publish
trust pins remain on the predecessor publisher/generator release in issue
#1094. They are **not** upgraded by this source scope. Therefore a later LIVE
publisher/generator upgrade does not itself authorize or silently update the
Drive-ingest operator. A separate source/LIVE decision is required before
post-ingest automatic sitemap refresh can trust the successor pair.

## Next gates

After merge, any host replacement requires a fresh exact LIVE authorization
bound to the merged RPi5_main SHA, installed predecessor blobs, marker/lock
state and no-retry semantics. Sitemap publication is a later separate LIVE
gate with fresh catalogue and prior-sitemap SHA-256 values.

---

## Current source-only SEO successor: issue #1456 (2026-11-11)

The section above documents the **historical #1094 upgrade** and its then-reviewed
release. The reviewed `coloring-pages` source now differs:
`coloring-pages/main@a44f07ebe0dcf9c33efcde8f05c2fa528479c26d`,
merged PR #482, exact upstream generator blob
`f4ffaa4293f9c46f475f96d4409f05ff347a7590`.
The source handoff `deploy/sitemap-publication-handoff-v1.json` specifies
**10 ordered static canonical URLs** (root, Kita, Tiere, Fahrzeuge, Alphabet,
Lernen, Figuren, Jahreszeiten, Essen & Natur, `/kalender.html`),
then the deterministic catalogue-backed detail IDs. Both newly requested
URLs are existing public pages with their own canonical links; no runtime
catalogue, IDs, media or routing change is required.

For the newly pinned fixed-path upgrade script, the **predecessor** is exactly:

- publisher `4ade38f1225f4c1bc102fda8d5538f9262695d43`;
- generator `5d1d37c32573aa8ac0d91f45b73938638fd183e9`.

The **source successor** is exactly:

- publisher `3263845045f6d38f31ff359158be90ab59006240`;
- generator `f4ffaa4293f9c46f475f96d4409f05ff347a7590`.

The new publisher checks the same strict, ordered, single-source URL set and
the exact generator blob. The existing exact-upgrade procedure retains its
staged two-file replacement, nonblocking Drive-ingest advisory lock, root
owner/mode checks, frozen exact-main checkout, marker-state checks, fsync,
old/new SHA guards and fail-closed handling. `os.replace()` is atomic for
**each file**, not for the pair: independent writer quiescence must be verified
before any separately owner-authorized LIVE upgrade.

**Important separate trust boundary:** `ops/bin/coloring-pages-drive-ingest`
and the historical first-install-only installer remain pinned to their
older release. They are **not** changed or enabled in this source scope.
If the post-ingest marker is enabled, the old ingest trust pin will reject
the newer publisher/generator and report a stale sitemap after content
publication; a separate reviewed source and owner LIVE decision is required
to upgrade that trust. Do not assume marker absence from GitHub. A
read-only verification of the installed operator/generator, marker, shared
lock, and all catalogue writers is required before a future host action.

This issue does **not** install/restart services, update production
`sitemap.xml`, rewrite the catalogue, submit Search Console, modify
Cloudflare, or authorize automatic post-ingest sitemap updates. The two
remaining LIVE decisions are separate: (1) exact fixed-path two-file upgrade,
(2) one-shot sitemap publication bound to a fresh catalogue SHA-256 and prior
sitemap SHA-256. A static source merge does not perform either mutation.
The previously observed 477 detail URLs would yield 487 entries if unchanged;
do not treat this conditional count as a current protected-runtime baseline.

Official references:
- https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- https://docs.python.org/3/library/os.html#os.replace
- https://man7.org/linux/man-pages/man2/flock.2.html

---

## SEO follow-up: post-publish Drive ingest trust source #1458 (2026-11-11)

The **source-only** `ops/bin/coloring-pages-drive-ingest` post-ingest trust pins
now match the reviewed ten-static-URL publisher/generator pair:

- fixed installed publisher `/usr/local/bin/coloring-pages-sitemap-publish`:
  Git blob `3263845045f6d38f31ff359158be90ab59006240`;
- fixed installed generator
  `/usr/local/share/coloring-pages/coloring-pages-sitemap`:
  Git blob `f4ffaa4293f9c46f475f96d4409f05ff347a7590`;
- resulting **source** Drive ingester Git blob:
  `c4e2f67e0154f705e2d46db9dcc87e6a69b108fd`.
  The previously installed/source ingester was
  `b10dc43bceb8ac3b77d8af47661b11a4ca50ea90`.

Only the two `SITEMAP_OPERATOR_BLOB` and `SITEMAP_GENERATOR_BLOB`
constants change in the Drive ingester. A valid root-owned `0444` marker
with exact bytes `coloring-pages-sitemap-post-publish-v1\n` is **still**
required, and the reviewed Git blobs must match **both** installed files.
There is no fallback trusting old or mixed binary pairs. The same
after-new-ingest-receipt, after-lock-release, no-timer `--check` then
single SHA-guarded `--apply` semantics and fail-closed `STALE` status
remain unchanged.

**Critical LIVE ordering:** the last authorized read-only host inspection
found the marker already enabled, while installed ingester and publisher/
generator were still the predecessor pair. Neither this source merge nor the
existence of that marker grants permission to install or start using new
binaries. A two-file publisher/generator upgrade, an **independent**
Drive-ingester source-to-installed update, and a one-shot sitemap publish
each cross separately authorized LIVE boundaries. A mixed old/new pair
will cause the post-ingest hook to stop with `STALE phase=TRUST` after
a successful content receipt; do not retry the ingest, rollback, toggle
the marker or automatically repair files.

Before any future LIVE action, revalidate exact host/main, installed Git blobs,
the enabled marker, writable catalog/sitemap actors, active timer/service
state, shared advisory lock and staged-file absence. The publisher upgrade
is a **non-transactional two-file** swap; independent writer quiescence must
cover its entire mutation window. A separate, independently reviewed
installed Drive-ingester upgrade method/authorization must be identified
and approved: do **not** use the historical first-install-only installer or
an unreviewed direct overwrite. No new source change authorizes a host
mutation or standing future `PUBLISH` operation.

Preserve the immutable historical
`ops/contracts/ausmalwiese-sitemap-cutover-v1.json` record; its older
`candidate_release.drive_ingest_git_blob` still describes that earlier
cutover, not the new current source. Focused CI tests bind the current
ingester source to the reviewed publisher/generator bytes and reject
predecessor/mixed installed pairs before subprocess execution.

Google sitemap documentation:
https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap .
The shared lock is advisory; Python flock documentation:
https://docs.python.org/3/library/fcntl.html .

---

## Source-only coordinated triple upgrade: issue #1460

**Current owner-visible status:** source-only preparation, no host authority. The
reviewed successor to the **two-file** upgrade is a separate fixed-path
`scripts/upgrade-coloring-pages-sitemap-suite-v1.py`. The historical
`scripts/upgrade-coloring-pages-sitemap-publisher-v1.py` is **unchanged**.
Do not use the historical two-file procedure for this enabled-marker rollout.

### Exact release, targets and immutable candidates

| Installed target | Required OLD Git blob | Pinned NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `5d1d37c32573aa8ac0d91f45b73938638fd183e9` | `f4ffaa4293f9c46f475f96d4409f05ff347a7590` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `4ade38f1225f4c1bc102fda8d5538f9262695d43` | `3263845045f6d38f31ff359158be90ab59006240` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `b10dc43bceb8ac3b77d8af47661b11a4ca50ea90` | `c4e2f67e0154f705e2d46db9dcc87e6a69b108fd` | root:root 0755 |

The exact tracked `RPi5_main/main` SHA, clean checkout and script's own
tracked Git blob are checked through fixed-path, privilege-separated
`runuser`/Git before reading any candidates. No remote fetch, checkout
update, arbitrary source root or URL can be supplied. The root-only CLI
requires a separately reviewed exact `--expected-rpi5-main-sha` and
`--expected-marker-state=enabled|absent`, and **only** `--check` or
`--apply`. Marker bytes, root ownership, regular file type, modes and
shared existing Drive-ingest advisory lock inode are checked without
replacing the marker.

**Mandatory quiescence:** `--check` and `--apply` both check, via fixed
read-only `systemctl show`, that
`coloring-pages-admin-publish.service` and
`coloring-pages-publish-request-bridge.service` are *loaded, inactive and
have no pending job*. The last read-only host observation saw the ADMIN
service **active**, so execution must **STOP** until a separate exact
owner authorization safely controls that entrypoint. The tool does **not**
stop/start/restart/disable any service or timer. These two systemd guards
plus the existing `flock` are **necessary, not sufficient** to prove no
unreviewed direct Docker importer, remote executor or manual catalogue
writer. Independent approved writer quiescence must cover the entire
upgrade window, including resumption policy; an on-demand future writer
cannot be blocked by advisory locks alone.

After successful frozen preflight, all three successor files are staged with
exclusive no-follow creation into their destination directories, verified
and fsynced **before the first replacement**. The only replacement order is
**generator → sitemap publisher → Drive ingester**, each individually
`os.replace`d, directory-fsynced and hash-verified. The three replacements
are **not atomic as a group**. Quiescence and marker identity are
rechecked before each replacement. A failure after any staged-file
creation consumes that exact LIVE grant, preserves all remaining stage/mixed
state for diagnosis, and **STOPs** — no retry, rollback, removal or cleanup,
even if a service remains stopped. The CLI never publishes `sitemap.xml`,
imports content or calls another installer.

### Future owner decisions — not granted by source merge

1. Review and authorize an exact maintenance window and current writer
   quiescence protocol, including any permitted ADMIN/service/timer lifecycle
   mutations and recovery consequences. **Do not infer a stop/restart right
   from the upgrade command.**
2. After fresh exact installed OLD SHA/marker/lock/stage/service evidence,
   issue a **separate** owner Composite LIVE grant for **one** root-run of
   this exact script with a frozen checkout SHA, fixed paths, both marker
   and writer-quiescence guards and no retry. Technical `--check` alone
   never authorizes `--apply`.
3. Independently authorize any required restoration of previously stopped
   services. Keep the producer contract stable and disallow new ingests in
   the mixed-version interval. Existing post-publish marker `enabled`
   does not itself authorize content ingestion or new sitemap writes.
4. Publish the ten-static-URL `sitemap.xml` in another exact owner-gated,
   catalogue-SHA-256/prior-sitemap-SHA-256 bound one-shot operation;
   verify identical local/public XML separately. No Search Console action
   is implied.

The operator remains source-only until all gates are met. These safeguards
are documented by the official manuals:
- https://man7.org/linux/man-pages/man2/flock.2.html
- https://docs.python.org/3/library/os.html#os.replace
- https://man7.org/linux/man-pages/man1/systemctl.1.html

---

## Bridge path activation guard — follow-up issue #1462 (source only)

The read-only RPi5 audit on `RPi5_main/main@059493133a6452cf7e0993ed9fac0c9c0f07ee4b`
found `coloring-pages-publish-request-bridge.service` **inactive** while
`coloring-pages-publish-request-bridge.path` remained **active / waiting /
enabled** with `Triggers=coloring-pages-publish-request-bridge.service`.
The ADMIN service was also **active**. Both conditions are **STOP** for the
three-file suite upgrade. No service, path, timer or file was changed in that
audit.

The reviewed `scripts/upgrade-coloring-pages-sitemap-suite-v1.py` now
inspects **three** exact systemd units on every writer-quiescence probe:

- `coloring-pages-admin-publish.service`: loaded, **inactive**, no job.
- `coloring-pages-publish-request-bridge.service`: loaded, **inactive**, no
  job; `TriggeredBy` must be exactly
  `coloring-pages-publish-request-bridge.path`.
- `coloring-pages-publish-request-bridge.path`: loaded, **inactive**, no
  job; `Triggers` must be exactly
  `coloring-pages-publish-request-bridge.service`.

All observations use fixed-path **read-only** `systemctl show` with
machine-parsable properties. Missing/duplicate/unexpected properties,
unexpected activation edges, active/waiting/activating/failed states,
pending jobs or command errors fail closed **before any staged file**.
The same guard is checked after stages and before each replacement; a
rearmed path after staging STOPs with partial files preserved and **no
retry, cleanup or rollback**. The post-publish marker and all old/new
binary blob pins remain unchanged.

A `.path` unit **can start its associated service even when the service
itself is inactive**, so merely stopping or checking the bridge service
does not isolate this ingress. A future owner-authorized maintenance plan
must explicitly control the ADMIN service **and** the bridge `.path`
activation (and any in-flight bridge service). This source guard **does
not stop, disable, mask, or restart** anything. Stopping those units and
later resuming them are distinct LIVE decisions; mere `enabled` unit-file
state is not itself the runtime trigger.

These fixed systemd checks and the shared advisory `flock` **do not
prove** that other direct Docker/manual/importer writers are absent, or
prevent a separate actor from starting units between checks. The owner
must independently establish and maintain exclusion throughout the
non-transactional three-file replacement window; check for external
writer/activation drift and STOP on uncertainty.

Official references:
- https://www.freedesktop.org/software/systemd/man/258/systemd.path.html
- https://www.freedesktop.org/software/systemd/man/262/systemctl.html

---

## Eleven canonical URLs — source successor #1577 (2026-12-05)

The #1577 consumer handoff at `coloring-pages/main@67ebd9cfe6a5b293f742132d8233e41e502cdab1` (`deploy/sitemap-publication-handoff-v1.json`) requires eleven static canonical URLs. The new `/herbst` entry is between `/essen-natur` and `/kalender.html`. The vendor is byte-identical to the consumer generator Git blob `b9042eddb3beaab5f04c015e328d789b600ab5ca`. An Opera read of public XML on December 5 showed 530 distinct URLs (520 detail, ten static; missing /herbst). This is a dated observation, not an installed-file baseline or a frozen catalogue count. Google Search Console reported the /herbst URL unknown to Google; sitemap inclusion helps discovery but does not guarantee indexing.

The then-current source-only fixed-path suite upgrade `scripts/upgrade-coloring-pages-sitemap-suite-v1.py` accepted **only** the following historical exact release pair (all three components required):

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `f4ffaa4293f9c46f475f96d4409f05ff347a7590` | `b9042eddb3beaab5f04c015e328d789b600ab5ca` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `3263845045f6d38f31ff359158be90ab59006240` | `ff8d9e9b65ee2eb067c0206410da0af74062a58b` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `c4e2f67e0154f705e2d46db9dcc87e6a69b108fd` | `9799119143bd961a340cac44c761bed124d9b58d` | root:root 0755 |

The #1460/#1462 ten-URL release is retained historically at `RPi5_main@143c491e8a4228ad55e79e442028063666c38b1d` and its completion receipts. The first-install, old two-file upgrade and historical cutover contracts remain unchanged. The historical #1577 three-file upgrade was repinned to this successor only; it is not a generic upgrade path and cannot accept a mixed or earlier installed release.

The publisher requires the exact eleven-URL ordered static prefix followed by sorted, unique catalogue detail URLs; missing, duplicate, noncanonical or reordered entries fail closed. Existing snapshot/hash, XML byte verification, size bounds, root-owned fixed paths and single atomic sitemap replacement are unchanged. Ingest trusts only the exact new pair, with the existing marker and no retry semantics. The upgrade retains the three existing systemd quiescence checks and reciprocal bridge trigger edges, same-inode advisory lock, exact checkout/self verification, marker revalidation, exclusive staging and fsync, and generator → publisher → ingest replacement order. No automatic service actions, rollback or cleanup have been added.

**Later owner gates, not granted here:** fresh installed OLD blobs, marker, lock/stages, checkout and all-writer evidence; exact maintenance quiescence; one reviewed root-run of the fixed successor suite; independently authorized writer restoration; separately authorized one-shot sitemap publication bound to fresh catalogue and prior sitemap SHA-256; verify matching loopback/public XML, exact canonical URL set and /herbst presence. Keep no-retry/rollback/cleanup failure semantics. Image sitemap extension, catalogue content changes, detail rendering changes and Search Console submission are excluded. Prior #485 measurement is independent.

Google references: https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap and https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls .

## Image sitemap — source successor #1631 (2026-12-15)

The consumer release at `coloring-pages@98e3cd8002c14629c576861053e81677d3efac79` (#659, PR #660) specifies the exact catalogue-backed image sitemap generator. The vendored bytes match its Git blob `8865756682465d8dd2f0831e0b8479be310facb7`. The same public sitemap retains the eleven static canonical URLs and sorted activity landing URLs; only actual public WebP previews are included. Ordered multi-page previews are deduplicated by first occurrence, with stable and full-SHA-256 filenames validated against the same activity ID. Static landing URLs have no image entries. The publisher independently derives each image set from the same locked raw catalogue snapshot and validates exact XML structure, namespaces, order, attributes, and image sets before staging. Entity/DTD/CDATA/comment and extra processing-instruction syntax is rejected before XML parsing; the existing size bound is retained alongside 50,000 URLs and 1,000 images per URL. No print originals, thumbnails, unrelated images, or fabricated filenames are emitted. The existing pinned-generator byte verification remains mandatory.

The fixed-path suite upgrade now accepts **only** the exact #1577 predecessor to #1631 successor pair (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `b9042eddb3beaab5f04c015e328d789b600ab5ca` | `8865756682465d8dd2f0831e0b8479be310facb7` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `ff8d9e9b65ee2eb067c0206410da0af74062a58b` | `94055489d4d9bec2621ede1c340f7598b1f4ae01` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `9799119143bd961a340cac44c761bed124d9b58d` | `8efae4cb66ddb4569686a7b0d4126ac4c01f42b6` | root:root 0755 |

The #1577 predecessor source is retained at `RPi5_main@b25d4eef005ce5e64b05c0af84b151580ebe11f1` and its issue/PR receipts. The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order. The existing ingest post-publish refresh path accepts only the new exact trust pair; it retains its check/apply fingerprint binding and no-retry behavior. No new publisher, timer, service action or first-install authority is introduced; historical installation and cutover contracts remain historical.

**Separate later owner gates:** Before host adoption, verify actual representative rendered public detail `src`/alt against catalogue previews (single/multi/content-addressed where present). Consumer #659 records EVIDENCE_MISSING for this check. STOP on contradictions. Fresh installed predecessor blobs, exact checkout, lock/stage/marker and independent all-writer exclusion must be proven. Exact owner maintenance/quiescence, guarded coordinated upgrade, writer restoration and catalogue/prior-sitemap-SHA-bound publication remain independently authorized. Verify matching loopback/public XML, exact canonical URL/image parity and subsequent catalogue-update freshness. Preserve existing fail-closed no-retry/rollback/cleanup semantics. No GSC submission or other external settings change. Source merge is not a LIVE receipt or indexing guarantee.

Google Search Central documents the image extension, supported WebP format, standard HTML image discovery, and the 1,000-image limit: https://developers.google.com/search/docs/crawling-indexing/sitemaps/image-sitemaps and https://developers.google.com/search/docs/appearance/google-images . Python XML security guidance: https://docs.python.org/3/library/xml.html#xml-security . Follow the separate #659 28/56-day Web/Image measurement plan after authorized publication.
---

## English sitemap — source successor (2026-12-23)

The consumer generator on `coloring-pages` main already emits English URLs, and the replacement-flow candidate lib (`ops/lib/coloring_pages_sitemap_candidate_v1.py`) already mirrors them, but the standalone publisher suite still validated and generated the German-only #1631 URL set. This successor brings the standalone suite to the same English-aware release. The vendored bytes match Git blob `800e6870edfaf9617c9b695de90e70638fa46743`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` (verified at `coloring-pages/main@5d5d58c`).

The URL set is now: **22 static canonical URLs** — the eleven German routes first, then the same eleven routes under `/en`, built by the identical prefix construction in the generator, the publisher and the candidate lib — followed, per catalogue activity in sorted order, by its German detail URL with its preview images and, **only if the catalogue record carries `translations.en` with a nonempty `title`**, immediately after it the English detail URL `/en/detail.html?id=...` with no image entries. The publisher derives the English ID set in its `PreviewMap` exactly as the candidate lib does and validates the same ordered set; forged or dropped English detail lines fail closed. The live catalogue currently carries no `translations`, so the English detail count is **0** until the catalogue carries them; the eleven English statics join the published set with the first publication from this release, and English detail lines then appear automatically per translated record.

The fixed-path suite upgrade now accepts **only** the exact current-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `8865756682465d8dd2f0831e0b8479be310facb7` | `800e6870edfaf9617c9b695de90e70638fa46743` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `d71dd56fa2c816979b5303247d8ec5b45a3877c1` | `0bb04eb964fbd9e870e5bf55d285c2f17ab83280` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `34c114175bf87b4510f75361ad8469417a9d1ba2` | `8c21286252396dc95e85e443aaebd8cc24b03601` | root:root 0755 |

OLD is the guarded release installed after the #1631 successor (its publisher/ingest source identities include the later guarded repins, which is why they differ from the #1631 NEW pair above). The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins for the publisher and ingester SHA-256 (`coloring_pages_replacement_execution_v1.py` `SOURCE_PINS` and `ops/contracts/coloring-pages-replacement-participants-v2.json`) moved to the new bytes in the same source change. The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order. The historical cutover contract and the first-install-only installer remain unchanged historical records.

**Later owner gates, not granted here:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) are separate LIVE decisions. Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

Google references: https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap and https://developers.google.com/search/docs/crawling-indexing/sitemaps/image-sitemaps .
---

## Hreflang sitemap — source successor (2026-12-23)

The generator now declares `xmlns:xhtml` and emits, for every DE/EN pair, three `xhtml:link` alternates (`hreflang="de"`, `hreflang="en"`, `hreflang="x-default"` → the German URL): always for the eleven static pairs, and for a detail pair only when the catalogue record carries `translations.en` with a nonempty `title`. English detail URLs now list the same preview images as their German counterparts. The vendored bytes match Git blob `efa33dc4dfd94861181fe8c281bf6c916a21a40d`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap`. The publisher and the replacement-flow candidate validate exactly this shape (namespace set, alternate order and hrefs, English image parity); forged, dropped or reordered alternates fail closed.

The fixed-path suite upgrade now accepts **only** the exact English-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `800e6870edfaf9617c9b695de90e70638fa46743` | `efa33dc4dfd94861181fe8c281bf6c916a21a40d` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `0bb04eb964fbd9e870e5bf55d285c2f17ab83280` | `aca5acc7ef5232638508ad325725373ea333da22` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `79d0092e67fda1981b53d1d490fff13ce35002a2` | `579958da4b965994a15bae3b49d741c490279618` | root:root 0755 |

The OLD ingester blob is the actually installed #1701 release: the #1702 CodeQL `usedforsecurity=False` source change was never installed on the host, so the upgrade predecessor is `79d0092e...`, not the #1702 source blob; installing NEW brings that fix live together with the new trust pair. The Drive ingester changes only in its two trust constants. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib's candidate-generator pin and the execution lib itself) moved to the new bytes in the same source change. The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

Google references: https://developers.google.com/search/docs/specialty/international/localized-versions and https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap .

---

## Topic-landings sitemap — source successor (2026-12-24, #709)

The generator now emits sixteen additional static topic-landing routes (DE+EN): /halloween plus the fifteen hero topics /weihnachten, /winter, /advent, /sommer, /fruehling, /ostern, /blumen, /sport, /einhoerner, /dinosaurier, /bauernhof, /obst, /gemuese, /meerestiere, /weltraum — 54 static URLs in total (27 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `ce69f1eca79ab37076943ee6a685ba377ff5c7ec`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 17-route pilot set (herbst + the sixteen above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact hreflang-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `efa33dc4dfd94861181fe8c281bf6c916a21a40d` | `ce69f1eca79ab37076943ee6a685ba377ff5c7ec` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `aca5acc7ef5232638508ad325725373ea333da22` | `a0b9f0bcca18998e8bfc12ae78e9ea56c78978b3` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `579958da4b965994a15bae3b49d741c490279618` | `62b0433126145df78a33170b06c148ad1e25d88a` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `7c22d972a6e5af361b1e7bfd5c3b2a090d902705` (PR #718). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Later owner gates, not granted here:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) are separate LIVE decisions under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

---

## Zahlen-lernen sitemap — source successor (2026-12-24, #722)

The generator now emits one additional static topic-landing route (DE+EN): /zahlen-lernen — 56 static URLs in total (28 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `5a8a26df27398df1ca6027910e25670b4d0c853f`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 18-route pilot set (herbst + the seventeen topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact topic-landings-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `ce69f1eca79ab37076943ee6a685ba377ff5c7ec` | `5a8a26df27398df1ca6027910e25670b4d0c853f` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `a0b9f0bcca18998e8bfc12ae78e9ea56c78978b3` | `e1634ab7b29ca88825713c34a3bba15b3f9e21bb` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `62b0433126145df78a33170b06c148ad1e25d88a` | `c24a7e7288788b4ea67159e1e1d4962b0065e37a` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `6b5f660c59cab74933b97d45ef2142755bcdd3f6` (PR #724). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-24 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Wildtiere sitemap — source successor (2026-12-25, #727)

The generator now emits one additional static topic-landing route (DE+EN): /wildtiere — 58 static URLs in total (29 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `5114f6b9a5d4f68ced3b22ed0887a433344b7eb0`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 19-route pilot set (herbst + the eighteen topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact zahlen-lernen-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `5a8a26df27398df1ca6027910e25670b4d0c853f` | `5114f6b9a5d4f68ced3b22ed0887a433344b7eb0` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `e1634ab7b29ca88825713c34a3bba15b3f9e21bb` | `1a02abec2de92c8f05e66d0a5cae73c0a9939def` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `c24a7e7288788b4ea67159e1e1d4962b0065e37a` | `2f823ce710c6afb4f497cf5e79568d4d634fd9b5` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `8f863aeb2ebebd83221fffd703f9ebfcfacd8f11` (PR #729). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Buchstaben sitemap — source successor (2026-12-25, #730)

The generator now emits one additional static topic-landing route (DE+EN): /buchstaben — 60 static URLs in total (30 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `257e8a8b09df0f0072ae47ce65951eb6e07cf891`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 20-route pilot set (herbst + the nineteen topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact wildtiere-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `5114f6b9a5d4f68ced3b22ed0887a433344b7eb0` | `257e8a8b09df0f0072ae47ce65951eb6e07cf891` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `1a02abec2de92c8f05e66d0a5cae73c0a9939def` | `0322a6039f529d8b96e52282ece6a60f0c8bcf61` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `2f823ce710c6afb4f497cf5e79568d4d634fd9b5` | `7604544536477ae43aeacf573dff61c51d2882d8` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `278db668d5f9066dc632e0797bf62301dc5e0e78` (PR #732). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Sankt Martin sitemap — source successor (2026-12-25, #733)

The generator now emits one additional static topic-landing route (DE+EN): /sankt-martin — 62 static URLs in total (31 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `679044c7bbc908d0b4c34762ec3e17b9466384f1`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 21-route pilot set (herbst + the twenty topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact buchstaben-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `257e8a8b09df0f0072ae47ce65951eb6e07cf891` | `679044c7bbc908d0b4c34762ec3e17b9466384f1` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `0322a6039f529d8b96e52282ece6a60f0c8bcf61` | `d3c7f2dc3df41beae1be41ade80929b8841291ed` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `7604544536477ae43aeacf573dff61c51d2882d8` | `bcf99c9538bb77c15d4509fb2fdb52a16a006d83` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `3ce8a504ee3a2be9ae2cd0ff8d9b81f13e668eaa` (PR #735). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Menschen sitemap — source successor (2026-12-25, #736)

The generator now emits one additional static topic-landing route (DE+EN): /menschen — 64 static URLs in total (32 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `e502395c30c529709d8a5a296c2ae100dc2c9552`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 22-route pilot set (herbst + the twenty-one topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact sankt-martin-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `679044c7bbc908d0b4c34762ec3e17b9466384f1` | `e502395c30c529709d8a5a296c2ae100dc2c9552` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `d3c7f2dc3df41beae1be41ade80929b8841291ed` | `731580877c422955debfced4beec254bfa981867` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `bcf99c9538bb77c15d4509fb2fdb52a16a006d83` | `0c6e323186a18d13ad6557af6ca3764744e2a604` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `1bc53cccedd24bb8eddb33b99f8d1afe33e6b116` (PR #739). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Haustiere sitemap — source successor (2026-12-25, #740)

The generator now emits one additional static topic-landing route (DE+EN): /haustiere — 66 static URLs in total (33 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `3e02813385160a78def0e7451f996ba0b0840152`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 23-route pilot set (herbst + the twenty-two topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact menschen-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `e502395c30c529709d8a5a296c2ae100dc2c9552` | `3e02813385160a78def0e7451f996ba0b0840152` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `731580877c422955debfced4beec254bfa981867` | `dec645df81cd97275121397c85da873d5e023d85` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `0c6e323186a18d13ad6557af6ca3764744e2a604` | `efa644cdb56dedd0db2d289623ec0f8647f8d366` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `4c4d71103bc86420c913de8bfd0250a1ed62ec84` (PR #742). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Blockwelt sitemap — source successor (2026-12-25, #743)

The generator now emits one additional static topic-landing route (DE+EN): /blockwelt — 68 static URLs in total (34 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `e3c7f39d288d1cc1dfe68263b6d55a5e581916c9`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 24-route pilot set (herbst + the twenty-three topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact haustiere-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `3e02813385160a78def0e7451f996ba0b0840152` | `e3c7f39d288d1cc1dfe68263b6d55a5e581916c9` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `dec645df81cd97275121397c85da873d5e023d85` | `996faf6582841695cbb588dd0cabe9bf47cb41cb` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `efa644cdb56dedd0db2d289623ec0f8647f8d366` | `9cbdb0e3e95bbf4ad41e82680c8c8945297d52a2` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `1b091f54430c50d41d334746b815866419941731` (PR #745). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Berufe sitemap — source successor (2026-12-25, #746)

The generator now emits one additional static topic-landing route (DE+EN): /berufe — 70 static URLs in total (35 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `f2038022e643a25b45c749b3b23489dc9bb54559`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 25-route pilot set (herbst + the twenty-four topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact blockwelt-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `e3c7f39d288d1cc1dfe68263b6d55a5e581916c9` | `f2038022e643a25b45c749b3b23489dc9bb54559` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `996faf6582841695cbb588dd0cabe9bf47cb41cb` | `e46aa4635735e88395a2d398e5bffba1b468e60c` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `9cbdb0e3e95bbf4ad41e82680c8c8945297d52a2` | `b1dbc950159f23ce383b399f8782f59770edd502` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `6f3e1dbe4f8cb1ad3cba3a9d6b4e9e5de1a20a88` (PR #748). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Ausschneiden sitemap — source successor (2026-12-25, #749)

The generator now emits one additional static topic-landing route (DE+EN): /ausschneiden — 72 static URLs in total (36 routes x DE/EN), ordered German-first then English, topics between /herbst and /kalender.html. The vendored bytes match Git blob `cd5a34eff1f35264ae42f5797964297e50481a73`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 26-route pilot set (herbst + the twenty-five topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact berufe-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `f2038022e643a25b45c749b3b23489dc9bb54559` | `cd5a34eff1f35264ae42f5797964297e50481a73` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `e46aa4635735e88395a2d398e5bffba1b468e60c` | `95f735bfe94b20a90ef61358e2b51202bb2d80d6` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `b1dbc950159f23ce383b399f8782f59770edd502` | `af5af0038168fbf379f0646364996b646e510851` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `9ba58c4e8ba8d4376f6a491f3309c1d78cdd3674` (PR #752). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## English slugs sitemap — source successor (2026-12-25, #751)

The generator still emits 72 static URLs (36 routes x DE/EN), but every English URL now uses the translated public slug from the generator's EN_PATHS table — the single source of truth for English slugs (e.g. /en/jobs for /berufe, /en/animals for /tiere, /en/preschool for /kita, /en/preschool/autumn for /kita/herbst, /en/calendar.html for /kalender.html). German URLs are byte-identical to the ausschneiden release. The vendored bytes match Git blob `368986a0c44249c11b5a24c1fbbe331d167a3fd9`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same EN_PATHS table and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed. The admin-publish Kita report paths and the goatcounter origin route table follow the same English slugs.

The fixed-path suite upgrade now accepts **only** the exact ausschneiden-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `cd5a34eff1f35264ae42f5797964297e50481a73` | `368986a0c44249c11b5a24c1fbbe331d167a3fd9` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `95f735bfe94b20a90ef61358e2b51202bb2d80d6` | `0120d517b27da5f1352829e6a422e23940b5a522` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `af5af0038168fbf379f0646364996b646e510851` | `cd3ff81c2c892c0911f0db0140be6c85171dc3a9` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `0f0f1245b62b3e5dd051a09c95f254f1f46c61be` (PR #754). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Tanzen sitemap — source successor (2026-12-25, #755)

The generator now emits one additional static topic-landing route (DE+EN): /tanzen (EN: /en/dancing) — 74 static URLs in total (37 routes x DE/EN), ordered German-first then English, topics between /ausschneiden and /kalender.html. The vendored bytes match Git blob `4d49c43b95e459233c9a0bbb9d3429425762454e`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 27-route pilot set (herbst + the twenty-six topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact English-slug-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `368986a0c44249c11b5a24c1fbbe331d167a3fd9` | `4d49c43b95e459233c9a0bbb9d3429425762454e` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `0120d517b27da5f1352829e6a422e23940b5a522` | `1febe9e357b11cf1b72f221640e2b786627ac9bd` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `cd3ff81c2c892c0911f0db0140be6c85171dc3a9` | `fdd7e03e3f76c53bd6ad48033114fa2dbcbfa07d` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `7986bcf62eb6efea2b029ea7bb8e8771ca9602b4` (PR #757). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Autos sitemap — source successor (2026-12-25, #758)

The generator now emits one additional static topic-landing route (DE+EN): /autos (EN: /en/cars) — 76 static URLs in total (38 routes x DE/EN), ordered German-first then English, topics between /tanzen and /kalender.html. The vendored bytes match Git blob `4b90d15dafd654f6fc6ed6271c2919cead84166e`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 28-route pilot set (herbst + the twenty-seven topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Tanzen-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `4d49c43b95e459233c9a0bbb9d3429425762454e` | `4b90d15dafd654f6fc6ed6271c2919cead84166e` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `1febe9e357b11cf1b72f221640e2b786627ac9bd` | `6cbad8c269971af9b27158e57dbbacefc7bfd957` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `fdd7e03e3f76c53bd6ad48033114fa2dbcbfa07d` | `5b04ee5da078e5281b8cd2c0041a01a9678c31b6` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `62e1b710fafb729eb208ddc9974c68332f595ef0` (PR #760). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Drachen sitemap — source successor (2026-12-25, #761)

The generator now emits one additional static topic-landing route (DE+EN): /drachen (EN: /en/dragons) — 78 static URLs in total (39 routes x DE/EN), ordered German-first then English, topics between /autos and /kalender.html. The vendored bytes match Git blob `e59bf60d448ac45eecc154887f4a9fb80c86839f`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 29-route pilot set (herbst + the twenty-eight topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Autos-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `4b90d15dafd654f6fc6ed6271c2919cead84166e` | `e59bf60d448ac45eecc154887f4a9fb80c86839f` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `6cbad8c269971af9b27158e57dbbacefc7bfd957` | `3cb65a1d7dbb2ae73893f808da7e40ff071d5bff` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `5b04ee5da078e5281b8cd2c0041a01a9678c31b6` | `6a22987de80921d599b366dc4c0ba946ff1b0f03` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `8be25652a8e24068d8034dadf67174352b7837cb` (PR #763). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Baufahrzeuge sitemap — source successor (2026-12-25, #764)

The generator now emits one additional static topic-landing route (DE+EN): /baufahrzeuge (EN: /en/construction-vehicles) — 80 static URLs in total (40 routes x DE/EN), ordered German-first then English, topics between /drachen and /kalender.html. The vendored bytes match Git blob `5a244c71f3bdd9b773f44f1ca01f870cb98fa539`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 30-route pilot set (herbst + the twenty-nine topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Drachen-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `e59bf60d448ac45eecc154887f4a9fb80c86839f` | `5a244c71f3bdd9b773f44f1ca01f870cb98fa539` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `3cb65a1d7dbb2ae73893f808da7e40ff071d5bff` | `ab3df675a02760d4e214a85ed0ec4bb7163bdbac` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `6a22987de80921d599b366dc4c0ba946ff1b0f03` | `9f3613abdb6c2964054bc71eab4e2f6f80067453` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `b74d7e8e521b1e879fa32d4d35d582142ab3217d` (PR #766). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Deutschland sitemap — source successor (2026-12-25, #767)

The generator now emits one additional static topic-landing route (DE+EN): /deutschland (EN: /en/germany) — 82 static URLs in total (41 routes x DE/EN), ordered German-first then English, topics between /baufahrzeuge and /kalender.html. The vendored bytes match Git blob `44fc2e3f67a52b3dccb1df25a89ff453b6ddcc46`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 31-route pilot set (herbst + the thirty topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Baufahrzeuge-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `5a244c71f3bdd9b773f44f1ca01f870cb98fa539` | `44fc2e3f67a52b3dccb1df25a89ff453b6ddcc46` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `ab3df675a02760d4e214a85ed0ec4bb7163bdbac` | `e3747a64c681ec2f011dae8c3fccb8c6bd8d382e` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `9f3613abdb6c2964054bc71eab4e2f6f80067453` | `8c40771053d17e84019e44c8390e0cbfa5cc19b2` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `b60e7a3c0db62fcfec689e06d3e4ccda64ca8ca8` (PR #769). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Babys sitemap — source successor (2026-12-25, #770)

The generator now emits one additional static topic-landing route (DE+EN): /babys (EN: /en/babies) — 84 static URLs in total (42 routes x DE/EN), ordered German-first then English, topics between /deutschland and /kalender.html. The vendored bytes match Git blob `0da7b284486f9264103092a62a12e32bbdde44dc`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 32-route pilot set (herbst + the thirty-one topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Deutschland-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `44fc2e3f67a52b3dccb1df25a89ff453b6ddcc46` | `0da7b284486f9264103092a62a12e32bbdde44dc` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `e3747a64c681ec2f011dae8c3fccb8c6bd8d382e` | `be22f72d1dfad8b4d17b97398aed27fd3dcba27c` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `8c40771053d17e84019e44c8390e0cbfa5cc19b2` | `d6ea5ebeb179e2d21fb6d850b5264395208d755f` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `daaa4d9a7cc832d5debf8b518fc427074f9eaae3` (PR #772). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.


## Märchen sitemap — source successor (2026-12-25, #773)

The generator now emits one additional static topic-landing route (DE+EN): /maerchen (EN: /en/fairy-tales) — 86 static URLs in total (43 routes x DE/EN), ordered German-first then English, topics between /babys and /kalender.html. The vendored bytes match Git blob `a47c028944f2b9ea3f32223bdb41f6086090c368`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 33-route pilot set (herbst + the thirty-two topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Babys-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `0da7b284486f9264103092a62a12e32bbdde44dc` | `a47c028944f2b9ea3f32223bdb41f6086090c368` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `be22f72d1dfad8b4d17b97398aed27fd3dcba27c` | `5930d9e12639812977837ea5bbb463fd609e7816` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `d6ea5ebeb179e2d21fb6d850b5264395208d755f` | `8aaa4a6cb45b93840f288e845568f53ee51c22dc` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `4d55066d51e8f68381295094976319f053051011` (PR #775). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-25 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.


## Wetter sitemap — source successor (2026-12-26, #776)

The generator now emits one additional static topic-landing route (DE+EN): /wetter (EN: /en/weather) — 88 static URLs in total (44 routes x DE/EN), ordered German-first then English, topics between /maerchen and /kalender.html. The vendored bytes match Git blob `081621e9e9364cdae0eddddea58844d3dc0a8244`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 34-route pilot set (herbst + the thirty-three topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Märchen-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `a47c028944f2b9ea3f32223bdb41f6086090c368` | `081621e9e9364cdae0eddddea58844d3dc0a8244` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `5930d9e12639812977837ea5bbb463fd609e7816` | `f2dd3735ff5360bde4566f57df799d934e892a09` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `8aaa4a6cb45b93840f288e845568f53ee51c22dc` | `046f9fc176f2d74534054aa7d36fc6bb89ebdeaa` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `5f4b77e52bbb2c76dd15c6411f6dbec758ce7a27` (PR #778). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Einsatzfahrzeuge sitemap — source successor (2026-12-26, #779)

The generator now emits one additional static topic-landing route (DE+EN): /einsatzfahrzeuge (EN: /en/emergency-vehicles) — 90 static URLs in total (45 routes x DE/EN), ordered German-first then English, topics between /wetter and /kalender.html. The vendored bytes match Git blob `cc1c1b6718feaf58c444a3ba50ce3e77c22cc8a9`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 35-route pilot set (herbst + the thirty-four topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Wetter-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `081621e9e9364cdae0eddddea58844d3dc0a8244` | `cc1c1b6718feaf58c444a3ba50ce3e77c22cc8a9` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `f2dd3735ff5360bde4566f57df799d934e892a09` | `e2900f4916cd8c47ddbbee515aacb3e78f967ecb` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `046f9fc176f2d74534054aa7d36fc6bb89ebdeaa` | `273ddd3119a63d3581ae620f3267e4339fcdaeec` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `f5d6cce248d1e355c4f16e243d96a9369d63fd75` (PR #781). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Verkehrsmittel sitemap — source successor (2026-12-26, #782)

The generator now emits one additional static topic-landing route (DE+EN): /verkehrsmittel (EN: /en/transportation) — 94 static URLs in total (47 routes x DE/EN), ordered German-first then English, topics between /einsatzfahrzeuge and /kalender.html. The vendored bytes match Git blob `8804391fdf2eb7b712ae6cbb1b7426c972901101`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 36-route pilot set (herbst + the thirty-five topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Einsatzfahrzeuge-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `cc1c1b6718feaf58c444a3ba50ce3e77c22cc8a9` | `8804391fdf2eb7b712ae6cbb1b7426c972901101` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `e2900f4916cd8c47ddbbee515aacb3e78f967ecb` | `bc970068e192de614d93ede1547e1a8579bd5b80` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `273ddd3119a63d3581ae620f3267e4339fcdaeec` | `25683f4748fb588328fb9ecd8a1e7156ecaf5ed8` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `c57aa81433fcfdf554670bcd960da139636101d5` (PR #785). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.
## Nikolaus sitemap — source successor (2026-12-26, #786)

The generator now emits one additional static topic-landing route (DE+EN): /nikolaus (EN: /en/st-nicholas-day) — 96 static URLs in total (48 routes x DE/EN), ordered German-first then English, topics between /verkehrsmittel and /kalender.html. The vendored bytes match Git blob `27ec2db6a26fa70f8bec2bb1a68a3a0d28ec1840`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 37-route pilot set (herbst + the thirty-six topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Verkehrsmittel-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `8804391fdf2eb7b712ae6cbb1b7426c972901101` | `27ec2db6a26fa70f8bec2bb1a68a3a0d28ec1840` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `bc970068e192de614d93ede1547e1a8579bd5b80` | `85d23183c6d98438087b1893630fa159741d8dce` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `25683f4748fb588328fb9ecd8a1e7156ecaf5ed8` | `a5e38f67c908c7ae2f4416797753dba4c95475e2` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `3017b8f0f83bfdc1426e491f165721f1c96e73cb` (PR #788). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Kuchen & Süßes sitemap — source successor (2026-12-26, #789)

The generator now emits one additional static topic-landing route (DE+EN): /kuchen-suesses (EN: /en/cakes-and-sweets) — 98 static URLs in total (49 routes x DE/EN), ordered German-first then English, topics between /nikolaus and /kalender.html. The vendored bytes match Git blob `9cd9fc9074423981a8ff30a0bcc9928c4d362444`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 38-route pilot set (herbst + the thirty-seven topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Nikolaus-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `27ec2db6a26fa70f8bec2bb1a68a3a0d28ec1840` | `9cd9fc9074423981a8ff30a0bcc9928c4d362444` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `85d23183c6d98438087b1893630fa159741d8dce` | `b585bddf29c315a352756089f0de8d66593c74aa` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `a5e38f67c908c7ae2f4416797753dba4c95475e2` | `847e872389aac0e4581d2297555ad9633b05bd97` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `16defbc44a449ce36e2f2b79e84321fc35c76f2f` (PR #791). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Lesen sitemap — source successor (2026-12-26, #792)

The generator now emits one additional static topic-landing route (DE+EN): /lesen (EN: /en/reading) — 100 static URLs in total (50 routes x DE/EN), ordered German-first then English, topics between /kuchen-suesses and /kalender.html. The vendored bytes match Git blob `3f8da3e4abecab67ad61ae70bee1b2781acc8db3`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 39-route pilot set (herbst + the thirty-eight topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Kuchen & Süßes-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `9cd9fc9074423981a8ff30a0bcc9928c4d362444` | `3f8da3e4abecab67ad61ae70bee1b2781acc8db3` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `b585bddf29c315a352756089f0de8d66593c74aa` | `67d36309847340eb8fdc8b9e8edfd7e67732ed63` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `847e872389aac0e4581d2297555ad9633b05bd97` | `bbc2b80f51647ac69e38c596af6bc520e7c92bf8` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `766d1702fb699c570d84f1b841d7dd6699193e9a` (PR #794). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.

## Schulanfang sitemap — source successor (2026-12-26, #795)

The generator now emits one additional static topic-landing route (DE+EN): /schulanfang (EN: /en/back-to-school) — 102 static URLs in total (51 routes x DE/EN), ordered German-first then English, the new topic route last after /lesen. The vendored bytes match Git blob `1dc4f79db76cdb52caf8d276db424014a3ba3a70`, byte-identical to `coloring-pages/tools/coloring-pages-sitemap` on coloring-pages main. The publisher and the replacement-flow candidates carry the same 40-route pilot set (herbst + the thirty-nine topics above) and validate exactly this URL set; any missing, duplicated, reordered or query-variant route fails closed.

The fixed-path suite upgrade now accepts **only** the exact Lesen-release predecessor to this successor (all three components required). These are source identities, not evidence of installed state:

| Fixed installed target | Exact OLD Git blob | Exact NEW Git blob | Mode |
| --- | --- | --- | --- |
| `/usr/local/share/coloring-pages/coloring-pages-sitemap` | `3f8da3e4abecab67ad61ae70bee1b2781acc8db3` | `1dc4f79db76cdb52caf8d276db424014a3ba3a70` | root:root 0444 |
| `/usr/local/bin/coloring-pages-sitemap-publish` | `67d36309847340eb8fdc8b9e8edfd7e67732ed63` | `488b3fb8a17d467346ece140e49183c9b7ee1574` | root:root 0755 |
| `/usr/local/bin/coloring-pages-drive-ingest` | `bbc2b80f51647ac69e38c596af6bc520e7c92bf8` | `2364cc58c01ceed5b64b0d08e443b7912a8b9f34` | root:root 0755 |

The Drive ingester changes only in its two trust constants, which now pin exactly the new publisher/generator pair. The replacement-flow participant pins (publisher, ingester, both sitemap candidate libs, the publication lib, the execution/runtime libs and the participants contract) moved to the new bytes in the same source change, and the coordinated replacement counterpart in coloring-pages was repinned to commit `394fb5b402f646f7a80e5c1d171b42ea90533b6e` (PR #797). The reviewed three-file upgrade keeps the existing exact checkout/source verification, shared lock inode, writer quiescence and reciprocal bridge activation checks, marker checks, exclusive staging/fsync, and generator → publisher → ingest replacement order.

**Owner gates:** the coordinated suite upgrade and the one-shot sitemap publication (bound to fresh catalogue and prior-sitemap SHA-256) were separately authorized by the owner on 2026-12-26 under `ops/contracts/ausmalwiese-sitemap-exact-upgrade-v1.json` ("separate-exact-owner-live-authorization"). Source merge is not a LIVE receipt; no host file, marker, service or published `sitemap.xml` changes with this source release.
