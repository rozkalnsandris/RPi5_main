# Ausmalwiese Stats Worker installed deploy boundary (#1118)

**Status: SOURCE UPDATE ONLY · predecessor runtime evidence exists, but this revision is not installed and grants no LIVE authority.**

This outcome closes the remaining trusted-execution gap for parent #996's
Stats Worker stage. The public Worker source is already correct; the stale LIVE
deployment is what still sends `/q` to the legacy host.

## Frozen application provenance

- repository: `rozkalnsandris/coloring-pages`
- immutable Worker/config provenance commit: `7030f5d4c3258cf8c198d2e1f46624cfde2dffad`
- operational installer checkout commit: `7030f5d4c3258cf8c198d2e1f46624cfde2dffad`
- Worker: `cloudflare/stats-worker.js`
- Worker Git blob: `cc0bc3d8e244e268b57e694e37a6ba27ce684d9a`
- Wrangler config Git blob:
  `3733263a391274f2b6b0f2023c8656565bde8e1a`
- target Worker: `coloring-pages-stats-v1`
- QR destination in the reviewed Worker:
  `https://ausmalwiese.de/`
- English QR destination in the reviewed Worker:
  `https://ausmalwiese.de/en/`

The exact deploy core in
`scripts/ausmalwiese_stats_worker_exact_deploy.py` is repinned to this
provenance. It remains a pure protocol core; only the separately installed
runtime below may provide authenticated transport.

## English QR (/en/q) source repin (not installed)

- Application commit: `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`, Worker Git blob `a467b66f741ef2b258bfbf6b137b1b190134773c`; unchanged Wrangler config `3733263a391274f2b6b0f2023c8656565bde8e1a`.
- New source verifier requires exact `ausmalwiese.de` host, HTTP-host filter, guarded 7/30-day ranges, `cloudflare_traffic_version:1`, HTTP Requests and its Cloudflare HTTP basis, plus the English QR destination `https://ausmalwiese.de/en/` bound to the shared `/q` + `/en/q` host route branch. Requests are not unique visitors or browser page views.
- Historical predecessor remains app `e6c1a4a4fa9f8a9c82dc73babd6b4a2a1bdd4d63`, Worker blob `c2ac9da6e0701103e0041b30db7dfbea4298f96c`, and original old-release SHA-256. These are immutable predecessor evidence.
- Existing `--upgrade-from` is launcher/release-only and rejects changed Worker or core via `upgrade_scope_drift`. Existing `--apply` rejects occupied root-owned targets. This repin cannot replace an installed package. A separately reviewed full-release replacement plus explicit LIVE authorization is required; neither is granted here.
- coloring-pages PR #682 is merged at `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`. The frozen source now keeps #368 Traffic host fields and #256 retired personalized-route HTTP 410 behavior together, and adds the English print-QR route `/en/q`. Any future Worker change invalidates this repin; provider/module bytes and LIVE zone verification remain distinct owner gates.
## Fixed installed layout

A future separately authorized installation may create only:

- `/usr/local/sbin/rpi5-ausmalwiese-stats-worker-deploy` — root:root 0500;
- `/usr/local/sbin/rpi5-ausmalwiese-stats-worker-deploy-provision` — root:root 0500;
- `/usr/local/libexec/rpi5-ausmalwiese-stats-worker-deploy/` — root:root 0700;
- `core.py`, `stats-worker.js`, `wrangler.stats-worker.jsonc`,
  `release.json` — root:root 0400.

The source-only installer requires exact clean `RPi5_main/main`. It also
requires the application checkout to be branch `main` at the exact operational
checkout commit `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`, while the Worker/config bytes must still
match the immutable provenance blobs from `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`. The pinned checkout
does not change Worker/config content or widen deploy semantics; unrelated
application working-tree changes do not widen the install scope.

The release manifest binds:

- exact `RPi5_main` source SHA;
- exact application commit;
- Worker/config Git blobs;
- SHA-256 of the launcher, provisioner, core, Worker and config bytes.

No credential or provider request is used by the installer.

The bounded upgrade path is repinned to the exact currently installed
predecessor package after the application-main reconcile: RPi5_main
`78e3e3aee5ef32386acc8031a955b7ddee803304`, launcher blob
`d64b2f330da67d9f95927d06bd1984f4aac4a343`, and release SHA-256
`e65d7b909482fe67629e1da0b42bc5a1b78f255397c01a789941240035b9b066`.
Upgrade preflight reconstructs that historical package from immutable Git
objects, verifies every installed package file as a non-symlink root-owned
single-link file with exact mode and SHA-256, and permits replacement of only
the launcher plus `release.json`. The provisioner, core, Worker and config must
remain byte-identical or the upgrade stops before mutation. A future upgrade
still requires separate owner LIVE authority and has no retry, rollback or
cleanup path.

## #1202 distinct full-release replacement (SOURCE ONLY — NOT INSTALLED)

`--replace-from=<exact previous release SHA-256>` is separate from `--upgrade-from`.
The only accepted predecessor is the verified installed **fully replaced** release
`f120d8e7d6d514d88a5547bde38f73096e33b1c98914092dd229781e9cb66d12` from reviewed `RPi5_main@4de373d20576e1fd5d8b13777094817b81b2dfb6`
(launcher Git blob `e7a1faaf3d2b4e7534170b87dfe3bbc5ed298fc4`), built from application
`3aa9bc82db444c1b25c726a6e5cf1b85f7cd2ef1` (Worker Git blob `e126e3c112129e8e3db6df9b2de6900d2d34b11d`).
The earlier two-file-upgraded release
`b91a67fb34014bf0425ab6d0e488c8239a3083738084beaa8323cd10b002f22d` and the prior original
release `e65d7b909482fe67629e1da0b42bc5a1b78f255397c01a789941240035b9b066` remain immutable historical provenance;
neither is accepted as the six-file replacement's installed predecessor. The old `--upgrade-from`
launcher/release-only operation and its original predecessor check remain unchanged.
A future preflight requires exact clean source checkout `main`, reviewed app checkout, verified
historical previous release, fixed root-owned directory metadata, a *names-only* inventory
of exactly `core.py`, `stats-worker.js`, `wrangler.stats-worker.jsonc` and `release.json`,
and independent historical proof of all six predecessor files from the exact
installed source and application commits, plus SHA-256 reconstruction of that
installed release; and for each of six
installed package files: no symlink, single link, exact root:root
mode and SHA-256 equal to the proven historical predecessor. It also requires
the exact sudo allowlist for each read and all six fixed `install -T` commands.
Missing rights, missing predecessor files, partial previous upgrades, unknown extra files,
unreviewed Worker source or configuration drift cause **STOP BEFORE FIRST WRITE**.

The full replacement is **six sequential, non-atomic privileged writes**:
provisioner, core, Worker source, Wrangler config, launcher, then release.json last.
It never creates a new directory and cannot change the credentials, Cloudflare settings,
permissions outside these six fixed package files or any provider state.
After the first write, ANY error or ambiguous result terminates in
`post_dispatch_unknown_state` with NO retry, rollback, cleanup or alternative executor.
A partial installation can leave the installed runtime unusable; no automatic recovery
or resumable apply is provided. A future owner must explicitly decide whether this
non-atomic write risk and already-authorized sudo allowlist are acceptable, and inspect
the exact protected host baseline under a separate read/installation authorization.
**Do not execute `--apply` from this GitHub-only source approval.**
The legacy launcher/release-only `--upgrade-from` remains unchanged.

Source CI demonstrates only offline synthetic behavior, not actual root permissions,
host readiness, active Worker version, Cloudflare bindings, or authorization.
`coloring-pages` PR #682 is merged into `main` at `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`;
this candidate binds its English-QR Worker blob `a467b66f741ef2b258bfbf6b137b1b190134773c`.
Any later upstream Worker update needs a new reviewed provenance pin. This source-only
step does not authorize or prove a host installation or provider deployment.
## Protected credential

The only write credential path is:

`/etc/rpi5-secrets/cloudflare/ausmalwiese-stats-worker-write.json`

Expected metadata is root:root 0600 under the existing root-owned 0700
Cloudflare secrets directory. Exact fields are:

- `worker = coloring-pages-stats-v1`;
- account ID whose SHA-256 equals the reviewed account fingerprint;
- API token;
- exact zone IDs for `ausmalwiese.de` and `rozkalns.net`.

The provisioner accepts all four values only from the controlling
`/dev/tty` with echo disabled. It accepts no credential material through
argv, environment, stdin, GitHub, chat or logs and never creates/rotates a
Cloudflare token or changes its permissions. The credential file is an
exclusive single create with no overwrite.

A future operator must provision a token scoped only as narrowly as Cloudflare
permits for this Worker plus the read-only zone/route proofs required by the
runtime. This source does not create or widen that permission.

## Read-only preflight

The installed runtime first proves every installed byte and fixed source
identity before opening the credential.

Preflight requires exact confirmation:

`OWNER-AUTHORIZED-STATS-WORKER-PREFLIGHT`

and the exact Worker/config blob arguments.

It then performs two independently fresh, identical snapshots. Each snapshot
proves:

- one latest uploaded full Worker version;
- one 100%-active full Worker version;
- exact seven Worker routes across the two expected zones;
- exactly seven binding names/kinds;
- exact D1 and Rate Limiter identities/policy;
- secret names without secret values;
- fingerprints only for three existing plaintext bindings;
- compatibility date/flags and bounded non-handler runtime settings fingerprint;
- exact source-derived handler proof for every provider version whose code
  SHA-256 equals the reviewed candidate: sorted handlers must be exactly
  `fetch` and `scheduled`;
- version-specific provider-declared `main_module` bytes from Cloudflare's
  Worker Versions API with `include=modules`; the selected main-module
  SHA-256 must match the reviewed local Worker source bytes.

The preflight output is sanitized: fixed target/provenance labels, active/latest
version IDs, candidate code SHA-256, a canonical snapshot SHA-256, and whether
the deployed code differs from the reviewed candidate. It never emits account
ID, zone IDs, token, raw provider responses, raw routes, secret values or
plaintext variable values.

### Worker list consumed-invariant contract (#1126)

The provider list parsers deliberately validate only fields used by the trusted
deploy protocol. HTTP transport already requires status 200, bounded parseable
JSON, fixed endpoints, HTTPS and the existing request budget. Unused provider
schema decoration is not a runtime safety boundary.

For List Versions, `result.items` must be a non-empty list. Cloudflare
documents the first item as latest, so only `result.items[0].id` is consumed
and it must be a full UUID. `errors`, `messages`, `metadata`, `number`,
author/source data, later history entries and unknown unused fields are ignored.
If `result_info.page` is present it must be integer page 1; unrelated
pagination counters are not cross-validated because selecting the first latest
item does not require complete history.

For List Worker Deployments, `result.deployments` must be a non-empty list.
Cloudflare documents the first deployment as the latest deployment actively
serving traffic. Only its deployment UUID plus exactly one version UUID at
numeric 100 percent traffic are consumed. Timestamps, source, strategy,
annotations, author data, later historical deployments and unknown unused
fields are ignored. Optional `result_info.page`, when present, must be integer
page 1.

The deploy-critical gates remain unchanged: latest must equal active before
upload, seven routes across two zones, seven binding kinds, D1/rate-limit
identity, secret-name-only proof, plaintext fingerprints, compatibility/runtime
settings, version-detail/module SHA-256 proof, double-read snapshot equality,
one upload and one deploy maximum, and no retry/rollback/cleanup.

### Provider-declared main-module proof (#1130)

Cloudflare defines `main_module` as the name of the main module in the
`modules` array. Code proof therefore follows that provider-declared name
instead of assuming a literal filename. The runtime requires one bounded,
non-empty `main_module` string, selects exactly one module whose `name`
matches it, accepts only the existing JavaScript content types, base64-decodes
that module, and SHA-256 hashes the exact bytes. Missing or duplicate matches
fail closed. No fallback to `stats-worker.js` or any other module is allowed.

### Source-derived handler proof

Cloudflare's version metadata reports default-export handler names in
`resources.script.handlers`. Those names are derived from the Worker source,
so they are not part of the preserved runtime-settings fingerprint. For the
exact reviewed Worker blob
`a467b66f741ef2b258bfbf6b137b1b190134773c`, every provider version whose
main-module SHA-256 equals the reviewed candidate must report exactly the
sorted handler set `fetch`, `scheduled`.

The bounded non-handler settings fingerprint still includes
`script.named_handlers` plus runtime `exports`, `limits`,
`migration_tag` and `usage_model`. Bindings, compatibility date/flags and
those non-handler settings remain preservation gates.

The 2026-10-23 sanitized recovery differential observed the exact reviewed
candidate code with stable routes/bindings/date/flags. Only the source-derived
`handlers` component differed; active settings SHA-256 was
`d7e1df0e65ea784513f332e42409f3e80e1f6421aa1a15484c82b922b4282fd8` and
latest settings SHA-256 was
`16863f353cb7348990baf3c1cd6a448abba008304a95fb891ff61df3f22ebe77`.
No provider write occurred.

## Exact apply

Apply requires exact confirmation:

`OWNER-AUTHORIZED-STATS-WORKER-APPLY`

plus the frozen Worker/config blobs and the exact snapshot SHA-256 returned by
the immediately preceding preflight.

The deploy core re-reads the snapshot twice before the first write and rejects
any drift from the owner-bound digest.

Only two ordered provider writes are possible:

1. one Version Upload to
   `coloring-pages-stats-v1/versions?bindings_inherit=strict`, containing only
   the exact reviewed `stats-worker.js`, exact compatibility configuration,
   seven inherited bindings and fixed source annotations;
2. after post-upload proof, one deployment assigning the exact returned new
   version UUID to 100% traffic.

After upload, the old deployment must remain active while the new version is
latest, routes/bindings/non-handler configuration must remain unchanged, the
reviewed candidate's source-derived handler set must be exact, and the beta Worker
Versions `include=modules` response must prove the provider-declared main
module SHA-256 equals the reviewed local `stats-worker.js` source bytes.

After deployment, the new UUID must be both latest and 100%-active, the
deployment ID must change, all preserved configuration must still match, and
the same exact code SHA-256 proof must pass again.

Upload and deployment budgets are consumed before dispatch. Any transport
error, timeout, unexpected response or ambiguous provider state after either
dispatch is terminal. There is no retry, rollback, cleanup, fallback transport
or second write.

## Deploy-existing recovery (#1138)

The recovery lane exists only for the fail-closed state where the reviewed
candidate version is already the latest uploaded version but the prior active
version still serves 100% traffic. It never repeats Version Upload.

Read-only recovery preflight requires:

`OWNER-AUTHORIZED-STATS-WORKER-RECOVERY-PREFLIGHT`

It double-reads a snapshot that may have `latest != active`, verifies the
latest code SHA-256 equals the exact reviewed candidate while the active code
does not, requires the latest candidate's source-derived handlers to be exact,
and requires routes, bindings and all non-handler runtime configuration to be
preserved across the active/latest versions. Output is limited to the recovery
snapshot SHA-256, candidate code SHA-256, fixed provenance labels,
`recovery_required` and status. Provider version/deployment IDs and raw
provider data are not emitted.

Deploy-existing requires:

`OWNER-AUTHORIZED-STATS-WORKER-DEPLOY-EXISTING`

plus the exact recovery snapshot SHA-256. The runtime re-runs the same
double-read recovery proof before mutation. Any drift stops before a write.
The transport then permits exactly one deployment write with zero upload
writes, assigning the already-uploaded proven latest candidate to 100% traffic.

After dispatch, the runtime requires active and latest to converge on that
candidate, both code proofs to equal the reviewed candidate SHA-256, both
candidate versions to expose exactly `fetch` and `scheduled`, the deployment
identity to change, and routes/bindings/non-handler configuration to remain
preserved. Any dispatch ambiguity or failed post-verification is terminal.
There is no retry, rollback, cleanup or fallback path.

## Parent #996 flow

The owner-visible flow remains:

`MERGE -> one COMPOSITE LIVE`

Inside that future LIVE envelope:

1. Stats Gate A;
2. install/provision this Stats Worker runtime if needed;
3. sanitized Worker preflight -> exact upload/deploy -> public `HEAD /q` and `HEAD /en/q`
   acceptance;
4. sitemap/public acceptance if still required by fresh state;
5. final legacy-host redirect verification/write only if still required.

Fresh public evidence may show later stages already complete. The Composite
must always re-read actual state and skip already-satisfied mutation stages
rather than replay them.

## Cloudflare references

- Worker Script Version Upload:
  https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/versions/methods/create/
- Worker Versions list:
  https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/versions/methods/list/
- Worker Deployments list:
  https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/deployments/methods/list/
- Worker Deployments:
  https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/deployments/methods/create/
- Worker Versions with module content (`include=modules`):
  https://developers.cloudflare.com/api/typescript/resources/workers/subresources/beta/subresources/workers/subresources/versions/methods/get/
- Single Worker routes:
  https://developers.cloudflare.com/workers/configuration/routing/routes/

Machine contract:
`ops/contracts/ausmalwiese-stats-worker-runtime-v1.json`.

Offline regression:
`python3 tests/test-ausmalwiese-stats-worker-runtime-v1.py`.

This source grants no host install, credential read/provisioning, Cloudflare
request/upload/deploy, token/permission change, D1 write, sitemap publication,
legacy redirect write, DNS/WAF/Access/Tunnel/settings mutation, LIVE, retry,
rollback or cleanup authority.

## #1204 final source-only Traffic + privacy provenance (2026-10-24)

- Current reviewed `coloring-pages/main`: `d0b00304bb18af1a5a4dfd0b4d0f838c47cea9b1`, Worker Git blob `8790a8ddc3b83771088c4cceb16a3b57ce5d1c8b`, Wrangler config `3733263a391274f2b6b0f2023c8656565bde8e1a` unchanged.
- The exact deployment source verifier requires both #368 Cloudflare host-scoped HTTP Requests/range semantics and #256 HTTP 410 retirement for legacy personal writes/cookie endpoints, with aggregate Like/Print and erasure paths present.
- Old installed predecessor evidence remains immutable: app `e6c1a4a4fa9f8a9c82dc73babd6b4a2a1bdd4d63`, Worker `c2ac9da6e0701103e0041b30db7dfbea4298f96c`, prior-release SHA-256 `e65d7b909482fe67629e1da0b42bc5a1b78f255397c01a789941240035b9b066`. GitHub cannot verify today's installed predecessor.
- The six-file full replacement is sequential and non-atomic; host installation, permissions, protected installed package inspection and Cloudflare Worker upload/deployment remain separately owner-gated. No LIVE state change or host eligibility is evidenced by source CI.

## #1211 Traffic zone binding correction — SOURCE ONLY (2026-10-24)

The deployed Worker passed a one-shot version upload/deployment and public
`HEAD https://ausmalwiese.de/q` returned 302 to the canonical homepage. The
public Traffic API passed schema checks but returned 0 HTTP requests, visits
and crawler requests for both 7 and 30 days. The actual Cloudflare zone
dashboard independently showed approximately 2.96k HTTP requests and 317
visits in a different (24-hour) period. Do **not** interpret these differing
windows/metric definitions as directly comparable counts.

A separately authorized, sanitized Cloudflare Dashboard comparison proved:
the Worker `CF_ZONE_TAG` plaintext binding does **not** identify the current
`ausmalwiese.de` zone; `CF_ANALYTICS_HOST` still names the old site but is
not used by the current Traffic query. The current Worker source deliberately
uses `clientRequestHTTPHost: "ausmalwiese.de"` and
`requestSource: "eyeball"`. The exact provider binding is the identified
misconfiguration. No raw zone IDs, account IDs, binding values or tokens
belong in source, GitHub, chat or printed diagnostics.

Source-only protocol `scripts/ausmalwiese_stats_zone_binding_v1.py` is a
**pure function**, not an installed executable: it has no credentials,
network transport, CLI, shell or standalone owner authorization. It needs
the existing reviewed exact-source protocol core and a separately installed,
reviewed trusted adapter. It cannot be used directly to change LIVE.

The future trusted adapter must authenticate the official
`ausmalwiese.de` zone identity and active status with the Cloudflare API,
allowlist the identity, and privately pass its Zone ID through
`verified_zone_id`. It must preserve existing root-owned installed
provenance checks, own the current read-only Cloudflare transport, enforce
the owner's distinct exact LIVE authorization **outside** the pure core,
and spend at most one upload and one deploy budget *before* dispatch.
No generic API/editor/browser mutation, new credential provisioning, secret
printing, retry, rollback, cleanup or fallback executor is allowed.
The existing protected installed runtime remains unchanged and does not
install the #1211 adapter. Source-only
`scripts/ausmalwiese_stats_zone_binding_adapter_v1.py` now supplies the
narrow missing bridge: it accepts only an injected instance of the already
reviewed Stats Worker transport in normal upload+deploy mode, requires the
reviewed candidate code SHA-256 and fresh write budgets, performs one fixed
official active-zone lookup for `ausmalwiese.de`, requires exactly one result
whose Zone ID equals the protected credential allowlist, and then delegates
only `read_snapshot`, `upload_version_once` and `deploy_version_once`.
It has no CLI, credential reader, HTTP client or installer. Therefore the
current host still cannot execute this proposal until a separately reviewed,
owner-authorized protected installation binds this adapter to exact installed
runtime/source provenance.

The pure protocol checks exact Worker module bytes, candidate hash and
handlers via the already trusted collector; double-reads active=latest at
100% traffic and the official zone identity; requires the owner-bound
preflight snapshot digest and active UUID; rejects an already-correct zone.
It copies the proven Version Upload metadata from the existing core,
replacing **only** the `CF_ZONE_TAG` inheritance entry with one
`{name: CF_ZONE_TAG, type: plain_text, text: <trusted zone ID>}`. The
other six bindings use `inherit` from `latest` with
`bindings_inherit=strict` (provider refuses missing inherited bindings).
The identical Worker source module is reuploaded. After upload, the old
version must still be active; the newly uploaded version must differ
**only** in `CF_ZONE_TAG` fingerprint. Provider module code hash,
the exact four routes, both secrets' kinds (never values), the other
five binding fingerprints, compatibility flags/date and settings
fingerprint must match. Only then may it deploy the new UUID to 100%.
Independent post-deploy read verifies both active/latest identities and
the sole binding change. Every uncertain post-dispatch state is terminal.

This is a provider **binding** fix, not a Worker code, route, secret,
Cloudflare permission or DNS modification. Source CI cannot prove LIVE.
Required distinct owner gates:
1. exact-head owner `MERGE` for this source-only PR (the stricter #1211
   issue gate applies even under AUTO-RUN FULL);
2. separately reviewed trusted adapter/runtime and exact host installation
   authorization;
3. separate, fresh exact Cloudflare Version Upload+Deploy owner LIVE gate
   following sanitized zone/version/binding preflight.
Finally compare Traffic 7/30-day HTTP Requests with the actual Cloudflare
Dashboard for the *same host, window, filters and definition*; validate
that errors/missing provider data do not masquerade as true zero traffic.
Do not reintroduce IP tracking, D1 traffic records or persistent visitor IDs.

Official provider contract:
https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/versions/methods/create/
Machine scope:
`ops/contracts/ausmalwiese-stats-zone-binding-v1.json`
Offline regressions:
`python3 tests/test-ausmalwiese-stats-zone-binding-v1.py`

## English QR (/en/q) final source-only provenance (2026-12-22)

- Current reviewed `coloring-pages/main`: `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`, Worker Git blob `a467b66f741ef2b258bfbf6b137b1b190134773c`, Wrangler config `3733263a391274f2b6b0f2023c8656565bde8e1a` unchanged.
- The exact deployment source verifier requires #368 Cloudflare host-scoped HTTP Requests/range semantics, #256 HTTP 410 retirement for legacy personal writes/cookie endpoints, and the English print-QR branch: `/en/q` on `ausmalwiese.de` redirects to `https://ausmalwiese.de/en/` and shares the `/q` print-QR aggregate. The frozen route inventory is seven routes across two zones.
- Previous candidate evidence is now the installed predecessor: app `d0b00304bb18af1a5a4dfd0b4d0f838c47cea9b1`, Worker `8790a8ddc3b83771088c4cceb16a3b57ce5d1c8b`. Older predecessor evidence remains immutable: app `e6c1a4a4fa9f8a9c82dc73babd6b4a2a1bdd4d63`, Worker `c2ac9da6e0701103e0041b30db7dfbea4298f96c`, prior-release SHA-256 `e65d7b909482fe67629e1da0b42bc5a1b78f255397c01a789941240035b9b066`. GitHub cannot verify today's installed predecessor.
- The installer's full-replace FROM-binding still names the pre-d0b00304 installed state; it must be re-bound by a separate reviewed change before this candidate can replace the installed d0b00304 package. The six-file full replacement is sequential and non-atomic; host installation, permissions, protected installed package inspection and Cloudflare Worker upload/deployment remain separately owner-gated. No LIVE state change or host eligibility is evidenced by source CI.

## Overview 30-day window final source-only provenance (2026-12-24)

- Current reviewed `coloring-pages/main`: `7f12260a627892635e3285a08516cc90415ff78d`, Worker Git blob `862fea2f33ea9c718f0c448e233d871c14100542`, Wrangler config `3733263a391274f2b6b0f2023c8656565bde8e1a` unchanged.
- coloring-pages PR #699 adds an opt-in `days` window (7 or 30) to `GET /api/stats/overview`: with a valid parameter each page gains `window_prints` summed from `daily_prints` and the response gains `print_window_days`; without the parameter the response is unchanged. The exact deployment source verifier now also requires the window markers (`SOURCE_OVERVIEW_WINDOW_DRIFT`). The homepage "Beliebte Themen" strip consumes the 30-day window.
- Previous candidate evidence is now the installed predecessor: app `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`, Worker `a467b66f741ef2b258bfbf6b137b1b190134773c`, installed release SHA-256 `a4fbacd2e00a18e7836fa4be7dd9517d47eabbadc4d8fa364ab6635a81455cad` from `RPi5_main@af483963faae0319717b36b7096366bdcef422ba`. The installer's full-replace FROM-binding is re-bound to that installed release in this same change. Older predecessor evidence remains immutable. GitHub cannot verify today's installed predecessor.
- The six-file full replacement is sequential and non-atomic; host installation and Cloudflare Worker deployment remain separately owner-gated steps performed under the standing task authorization. No LIVE state change is evidenced by source CI.

## Instagram /ig and QR per-language final source-only provenance (2026-12-27)

- Current reviewed `coloring-pages/main`: `3aa9bc82db444c1b25c726a6e5cf1b85f7cd2ef1`, Worker Git blob `e126e3c112129e8e3db6df9b2de6900d2d34b11d`, Wrangler config `3733263a391274f2b6b0f2023c8656565bde8e1a` unchanged.
- coloring-pages PR #803 adds the Instagram bio routes `/ig` and `/en/ig` with server-side per-language landing counts (`instagram-profile-de` / `instagram-profile-en`) and the additive `daily_print_qr_scans_by_lang` QR split; the overview gains per-language QR fields once the additive D1 migration is applied in the LIVE phase. The route inventory grows from five to seven routes. The exact deployment source verifier now also requires the IG/lang markers (`SOURCE_IG_LANG_DRIFT`), and its English-QR marker follows the refactored `isEn` branch with identical semantics.
- Previous candidate evidence is now the installed predecessor: app `7f12260a627892635e3285a08516cc90415ff78d`, Worker `862fea2f33ea9c718f0c448e233d871c14100542`, installed release SHA-256 `38799bf0910ab47be65f84b229af1eddae00b4199edfd1fba0a226df28ab5c39` from `RPi5_main@f00c6079dd6014beeb54465d8283efdeff530b2e`. The installer's full-replace FROM-binding is re-bound to that installed release in this same change. Older predecessor evidence remains immutable. GitHub cannot verify today's installed predecessor.
- The six-file full replacement is sequential and non-atomic; host installation, the additive D1 migration, the Cloudflare zone changes (remove the legacy `/ig` Single Redirect, add the two Worker routes) and the Worker deployment remain separately owner-gated steps. No LIVE state change is evidenced by source CI.

## Overview 30-day totals final source-only provenance (2026-12-27)

- Current reviewed `coloring-pages/main`: `7030f5d4c3258cf8c198d2e1f46624cfde2dffad`, Worker Git blob `cc0bc3d8e244e268b57e694e37a6ba27ce684d9a`, Wrangler config `3733263a391274f2b6b0f2023c8656565bde8e1a` unchanged.
- coloring-pages PR #804 adds 30-day totals to `GET /api/stats/overview` (`print_count_30d`, `qr_scan_count_30d`, `qr_scan_count_30d_de` / `qr_scan_count_30d_en`; UTC, today plus the prior 29 days), consumed by the admin Print panel (total / 7 days / 30 days). Routes, bindings and all existing fields are unchanged.
- Previous candidate evidence is now the installed predecessor: app `3aa9bc82db444c1b25c726a6e5cf1b85f7cd2ef1`, Worker `e126e3c112129e8e3db6df9b2de6900d2d34b11d`, installed release SHA-256 `f120d8e7d6d514d88a5547bde38f73096e33b1c98914092dd229781e9cb66d12` from `RPi5_main@4de373d20576e1fd5d8b13777094817b81b2dfb6`. The installers full-replace FROM-binding is re-bound to that installed release in this same change. Older predecessor evidence remains immutable. GitHub cannot verify todays installed predecessor.
- The six-file full replacement is sequential and non-atomic; host installation and Cloudflare Worker deployment remain separately owner-gated steps performed under the standing task authorization. No LIVE state change is evidenced by source CI.
