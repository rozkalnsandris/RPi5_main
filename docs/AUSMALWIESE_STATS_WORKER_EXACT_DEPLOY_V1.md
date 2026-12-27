# Ausmalwiese Stats Worker: exact-version operator source (#1032)

**SOURCE CORE ONLY · repinned for overview 30-day print and QR windows · no standalone LIVE authority.**

This is the RPi5_main protocol core for one future owner-gated update of Cloudflare Production Worker `coloring-pages-stats-v1`, to use the already-merged `https://ausmalwiese.de/` QR redirect destination and the already-merged `https://ausmalwiese.de/en/` English QR redirect destination. Its trust boundary ends at the pure fixed-protocol Python module. **It is not an executable Cloudflare deployment tool in its current state** and does not claim to prove the live deployment. A separately security-reviewed, installed and explicitly owner-authorized protected adapter, credential provision and exact LIVE permission remain prerequisites.

## Frozen source & account

Current #1118 installed-runtime boundary: `docs/AUSMALWIESE_STATS_WORKER_RUNTIME_V1.md`. The pure core remains non-runnable by itself; its current source/config provenance is frozen for that reviewed runtime package.

- GitHub issue: `RPi5_main#1032`, single outcome; no changes to redirect issue `RPi5_main#996`.
- Source: `rozkalnsandris/coloring-pages@7030f5d4c3258cf8c198d2e1f46624cfde2dffad`, `cloudflare/stats-worker.js`, exact Git blob `cc0bc3d8e244e268b57e694e37a6ba27ce684d9a`.
- Existing app-side contract merged in `coloring-pages#248`: `deploy/stats-worker-exact-source-v1.json`. This RPi5 contract deliberately repeats and pins the exact Worker, routes and seven bindings.
- Independently reviewed Cloudflare account SHA-256 fingerprint: `3239859bf3aeb05fe2ca1d41545615bf689801fa347de533cc2ece45ead98b34` from `ops/contracts/ausmalwiese-worker-settings-account-binding-v1.json`; fingerprint is not an account ID or authority to use credentials.
- RPi5 contract: `ops/contracts/ausmalwiese-stats-worker-exact-deploy-v1.json`.
- Static offline check: `python3 scripts/ausmalwiese_stats_worker_exact_deploy.py --check-contract` returns `SOURCE_CONTRACT_OK_NOT_LIVE_PROOF`. Any other CLI argument returns STOP. `python3 tests/test-ausmalwiese-stats-worker-exact-deploy-v1.py` mocks both mutations with no network. The normal `make validate` test suite must pass on the PR head.

## Seven preserved Production bindings

Cloudflare *API* types are `d1` and `ratelimit` (the Dashboard displays them as D1 database / Rate limiter). The other API types are `plain_text` and `secret_text`. Existing fixed bindings:

| Binding | API type | Future verified target |
| --- | --- | --- |
| `DB` | `d1` | Same independently pinned D1 database |
| `RATE_LIMITER` | `ratelimit` | Same namespace, limit/period and policy |
| `PUBLIC_ORIGIN` | `plain_text` | Same legacy value |
| `CF_ANALYTICS_HOST` | `plain_text` | Same value |
| `CF_ZONE_TAG` | `plain_text` | Same value |
| `VISITOR_HMAC_KEY` | `secret_text` | Existing secret, neither read nor hashed |
| `CF_ANALYTICS_API_TOKEN` | `secret_text` | Existing secret, neither read nor hashed |

All seven are included in the future upload metadata as *exactly seven* `{"type":"inherit","name":"…","version_id":"latest"}` entries. The multipart upload **must** use `bindings_inherit=strict`, fixed `main_module=stats-worker.js` and exact reviewed code bytes. Secrets are never included in their original form. **No arbitrary Wrangler deploy / absent D1 or rate-limiter binding / raw vars / OAuth-cache fallback.**

Cloudflare's Workers **Script Version Upload** inheritance is from the most recently uploaded Worker version, *not necessarily the deployed one*. Only if a freshly confirmed full `latest_uploaded_version == active_version` and active traffic is exactly 100% can inheritance be proposed. A newer draft or split deployment is **STOP BEFORE MUTATION**. The upload's `inherit` default to `latest` is never interpreted as a pinned UUID; a separately verified equality gate is required.

## Five Routes (both zones, never mutate routing)

- `coloring.rozkalns.net/api/stats/*` in zone `rozkalns.net`
- `ausmalwiese.de/api/stats/*` in zone `ausmalwiese.de`
- `www.ausmalwiese.de/api/stats/*` in zone `ausmalwiese.de`
- `ausmalwiese.de/q` in zone `ausmalwiese.de`
- `ausmalwiese.de/en/q` in zone `ausmalwiese.de`

Route owners and the complete route inventory must remain exactly unchanged. No route/DNS/Access/WAF change is part of this job.

## Trusted snapshot required from future protected adapter

`validate_snapshot()` expects sanitized, bounded exact fields (complete active/latest version UUIDs, 100% traffic, deployment UUID, account fingerprint, seven binding names/API kinds, seven zone-owned routes, and active/latest compatibility config). Three nonsecret variables and D1/rate-limit identities are checked as **SHA-256 fingerprints** computed inside the trusted reader; secret fingerprints must be `null`. Full active/latest code SHA-256 fingerprints must also be independently established by the trusted reader from provider-returned version code, not inferred from a GitHub source file or a caller claim; if raw code cannot be proven, STOP without deployment. An overall fingerprint of other settings and compatibility flags/date is retained and compared. It must be possible to independently prove the candidate has **no other bindings/routes/settings**; unknown/extra fields, unknown configuration, pagination or split traffic are STOP.

**These Python dicts do not establish authenticity.** The trusted reader must independently authenticate Cloudflare's account/zone/Worker identity, prove its list responses complete (including pagination and version ordering), fetch the full deployed and newest uploaded UUID and associated version metadata, and produce typed sanitized evidence. Browser screenshots, supplied JSON, local fixtures, old SHA or CLI option names cannot substitute for that evidence. The future transport implementation and credential installation need separate technical/security review and explicit owner authorization; neither is delivered here.

## Frozen future two-stage mutation protocol (not authorized)

1. Before first write, verify exact source blob, RPi5 checkout/release identity, trusted account fingerprint, all routes/bindings/config and **twice** read the identical active/latest 100% full version. Bind an immutable operator receipt and owner-signed exact permission for this Worker/source/config/version; the pure `approved` dict in mocked tests is **not owner authorization**.
2. **First mutation:** one Version Upload for the fixed JS source with `bindings_inherit=strict` and all seven `inherit` declarations. On dispatch uncertainty, timeout or error: STOP, no retry or alternate upload, rollback or cleanup.
3. Read back the new full UUID as latest uploaded. Confirm the originally deployed UUID/deployment has *not changed*, all seven inherited bindings and all seven routes are unchanged, the compatibility date/flags and overall settings fingerprints are unchanged, and the new version has exactly the reviewed source bytes (the trusted reader must independently obtain code-level bytes and hash them, not assume an arbitrary ETag equals SHA-256). The pure protocol compares the uploaded version code SHA-256 with the exact source bytes presented to it and fails closed if different or unavailable. Missing exact code proof is **STOP AFTER UPLOAD**.
4. **Second mutation**, only inside an explicitly preapproved composite LIVE envelope: one `POST /accounts/{account}/workers/scripts/coloring-pages-stats-v1/deployments` with `strategy=percentage` and exactly `[{"version_id": "<NEW-FULL-UUID>", "percentage": 100}]`, never `force=true`.
5. Read back the new 100%-active full UUID and changed deployment ID; preserve all seven binding kinds and targets and seven zone-owned routes, and compare the active and latest code SHA-256 to the frozen candidate; verify public `HEAD /q` gives HTTP 302 to `https://ausmalwiese.de/` and `HEAD /en/q` gives HTTP 302 to `https://ausmalwiese.de/en/`, no-store, plus Stats GET endpoints. `GET /q` or `GET /en/q` may increment D1 and must NOT be invoked without separately authorized production analytics write/testing approval. No PUBLISH/import/sitemap/legacy-301 or resumed writers.

The source core defines `future_run_once(trusted, approved, worker_bytes)` for **offline unit simulation**. It has **no source-checkout runnable deployment command**, no credential reader, no direct Cloudflare HTTP client, no installer, no token refresh and no unsafe fallback. A separately installed protected execution boundary must ensure the operator's production calls bind to exactly the reviewed endpoints and are authorized, enforce no HTTP redirects, TLS verification, bounded response sizes/timeouts, and no implicit transport retries. It must independently prove source identity and comprehensive provider metadata before dispatching either write; the current source does not establish LIVE readiness. Any post-mutation mismatch requires STOP with minimum read-only evidence, never rollback or cleanup.

**Important:** two API writes (Version Upload, then Create Deployment) are not atomic. An exact future composite LIVE decision must explicitly permit both in order and describe partial failure handling; do not conceal upload as a read-only prepare step. One code/metadata upload is itself a LIVE mutation and consumes the authorization. This source scope neither installs nor provisions the trusted transport, requests/reads credentials, changes permissions, nor grants any authorization.

## Official references

- [List Worker Versions](https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/versions/methods/list/) — first version is latest uploaded.
- [Get Worker Script Version](https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/versions/methods/get/) — version resources and bindings.
- [Upload Worker Version](https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/versions/methods/create/) — `bindings_inherit=strict` and `inherit` behavior.
- [List Worker Deployments](https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/deployments/methods/list/) — active traffic splits.
- [Create Worker Deployment](https://developers.cloudflare.com/api/resources/workers/subresources/scripts/subresources/deployments/methods/create/) — exact version and 100% traffic.
- [Multipart upload metadata](https://developers.cloudflare.com/workers/configuration/multipart-upload-metadata/).

## Gate summary

`#1032` ends at GitHub branch/PR, offline tests, CI and Ready review. **No MERGE, credentials, Cloudflare LIVE, RPi5 host operations or settings changes** occur in this issue. Any operator install, credential provision, API read/write, secret preservation proof, or LIVE deployment requires a fresh exact owner decision and actual access rights. If that trust boundary cannot be completed, status is `SOURCE READY / LIVE STOP`.

## English QR (/en/q) source-only gate

This candidate preserves the exact `ausmalwiese.de` HTTP-host filter and HTTP request API fields and the #256 personalized-route retirement, and adds the English print-QR route pinned by coloring-pages' exact-source contract v2: `ausmalwiese.de/en/q` redirects to `https://ausmalwiese.de/en/` through the same print-QR aggregate path as `/q`. The previously reviewed Worker `8790a8ddc3b83771088c4cceb16a3b57ce5d1c8b` (application `d0b00304bb18af1a5a4dfd0b4d0f838c47cea9b1`) is the installed predecessor; launcher-only upgrades cannot repin Worker/core. No Cloudflare or host mutation is authorized. coloring-pages PR #682 has been merged at `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`; this candidate is not installed, and any subsequent Worker change requires a fresh source review.

## Overview 30-day window repin (2026-12-24)

This candidate preserves every previously verified behavior (Traffic host fields, #256 retirement, `/q` and `/en/q`) and adds the overview endpoint's opt-in print window from coloring-pages PR #699, merged at `7f12260a627892635e3285a08516cc90415ff78d` with Worker blob `862fea2f33ea9c718f0c448e233d871c14100542`. The source verifier requires the window markers in addition to all earlier checks. The previously reviewed Worker `a467b66f741ef2b258bfbf6b137b1b190134773c` (application `586a8ff4052fcbb6b2b0da640e993cf480a6a29d`) is the installed predecessor.

## Instagram /ig and QR per-language repin (2026-12-27)

This candidate preserves every previously verified behavior (Traffic host fields, #256 retirement, `/q` and `/en/q`, overview window) and adds, from coloring-pages PR #803 merged at `3aa9bc82db444c1b25c726a6e5cf1b85f7cd2ef1` with Worker blob `e126e3c112129e8e3db6df9b2de6900d2d34b11d`: the Instagram bio routes `ausmalwiese.de/ig` and `ausmalwiese.de/en/ig`, which count a server-side landing (`instagram-profile-de` / `instagram-profile-en`) at the redirect to the UTM-tagged home pages, and the additive `daily_print_qr_scans_by_lang` split written alongside the shared QR total. The route inventory grows from five to seven routes across the two zones. The source verifier gains `SOURCE_IG_LANG_DRIFT` for the new markers, and the English-QR marker follows the refactored `isEn` branch with identical semantics. The previously reviewed Worker `862fea2f33ea9c718f0c448e233d871c14100542` (application `7f12260a627892635e3285a08516cc90415ff78d`) is the installed predecessor. The legacy Cloudflare Single Redirect for `/ig` must be removed and the two Worker routes added in the separate LIVE phase; no Cloudflare or host mutation is authorized by this source change.

## Overview 30-day totals repin (2026-12-27)

This candidate preserves every previously verified behavior (Traffic host fields, #256 retirement, `/q` and `/en/q`, overview window, Instagram `/ig` routes and the QR per-language split) and adds, from coloring-pages PR #804 merged at `7030f5d4c3258cf8c198d2e1f46624cfde2dffad` with Worker blob `cc0bc3d8e244e268b57e694e37a6ba27ce684d9a`: 30-day totals in the overview response — `print_count_30d`, `qr_scan_count_30d` and `qr_scan_count_30d_de` / `qr_scan_count_30d_en` (UTC, today plus the prior 29 days) — so the admin Print panel can show total / 7 days / 30 days for print actions and printed-QR visits in one place. No routes, bindings or settings change. The previously reviewed Worker `e126e3c112129e8e3db6df9b2de6900d2d34b11d` (application `3aa9bc82db444c1b25c726a6e5cf1b85f7cd2ef1`) is the installed predecessor. No Cloudflare or host mutation is authorized by this source change.
