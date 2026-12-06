# Private origin collector: source and rollout contract (#1274)

> Current direction (#1586, 2026-12-05): the legacy ID-only pre-response mirror and rollout below are historical and must not be activated for the new final-response contract. Consent-based Traffic remains the only approved production series. See the dormant final-response implementation at the end of this document.

Status: source implementation; **not installed or activated** by this PR.
The owner selected ordinary origin detail-request counting. coloring-pages #419
records that decision; #424 implemented the tested Nginx candidate at immutable
commit `5a88082bcbdf97ee5280117c3eed3cf33a13db46`.

This outcome delivers the actual host-side collector, systemd socket/service
integration, executable startup guards, synthetic tests and this rollout plan.
It does not modify the installed browser adapter, GoatCounter backend, database,
retention, tunnel, application image/mounts or public measurement.

## Runtime boundary

`ausmalwiese-goatcounter-origin.socket` owns exactly
`/run/ausmalwiese-pageview/origin.sock`. systemd creates the dedicated parent
directory as root, mode 0755; the socket is mode 0660, owned by existing
`ausmalwiese-pageview:ausmalwiese-pageview`. A future application directory bind
is read-only and needs the resolved collector supplementary group. Read-only
filesystem access still permits the intended IPC writes. Never mount credentials,
the DB or a broad host directory into the application container.

systemd passes one listening AF_UNIX stream descriptor named `origin` as fd 3.
Startup rejects a wrong PID/fd count/name/type/path, non-listening socket,
incorrect owner/group/mode or unsafe parent directory. The collector never
creates/unlinks a socket, uses abstract ingress sockets, or binds a TCP listener.
systemd retains its descriptor across a service restart; stopping the socket
unit removes its path. Stop socket **and** service when disabling the channel.

`origin-peer.json` is a new non-secret, root-owned, non-group/world-writable file
in the root-managed executable directory. Its exact schema is
`{"schema":"ausmalwiese.origin-peer.v1","uid":<verified-host-uid>,"gid":<verified-host-primary-gid>}`.
Both IDs must be explicit positive integers; there is no guessed 101 default.
Derive the effective **host-mapped** UID/GID of the exact application process from
authorized metadata, including user-namespace mapping. Supplementary socket-group
access and the primary UID/GID peer check are separate requirements. Unknown,
ambiguous or unexpected mapping stops rollout. Matching Host/Origin headers are
never credentials; Linux `SO_PEERCRED` admission occurs before request parsing.

The socket group limits access to explicitly wired local processes. UID reuse,
other authorized group members and privileged host administrators remain part of
the host trust boundary; peer credentials are not a container identity service.

## Fixed protocol and limits

- Exactly `POST /internal/origin-count HTTP/1.0`, four distinct headers with fixed
  Host, JSON Content-Type, Content-Length 21 and Connection close, and exactly
  `{"page_id":"0123456"}` with seven ASCII digits. No query/Origin/cookie/auth/
  referrer/IP/UA fields, duplicate/folded/extra headers, chunking or keep-alive.
- Each connection can produce at most one count. Any extra bytes already read
  with the message are rejected; later pipelined requests cannot be processed
  because the connection is closed. This is not exactly-once delivery.
- Four admitted worker threads maximum, socket backlog eight, no unbounded work
  queue, 512-byte request-header cap and 200 ms total inbound receive deadline.
  Saturation drops immediately. The kernel may cap the backlog further.
- Current catalog is independently checked for valid shape, duplicate IDs,
  visibility and renderable single/multi-page entries. Parsing is serialized,
  limited to 8 MiB and cached by descriptor metadata. Atomic replacement changes
  inode identity; current read/validation failure never uses an older catalog.
  The sandbox preserves the **directory**, not a bind of one catalog inode.
- Only `no_sessions:true` and `/origin-detail-request/<id>` are generated for
  the existing loopback GoatCounter count API. No other caller bytes are copied.
- A fresh numeric loopback connection uses one send attempt and a 150 ms total
  backend I/O deadline. Only HTTP 202 is accepted. Redirect, connection error or
  uncertain response drops without retry. No DNS, proxy environment, raw event
  queue, retry spool or response-body buffering.
- Read-only catalog I/O and Python scheduling are not hard real-time guarantees.
  systemd additionally bounds CPU to 25%, memory to 192 MiB, tasks to 12 and fds
  to 64; shutdown is bounded to two seconds. Memory/CPU pressure may lose counts.

The process uses the existing count-only credential delivered by systemd's
`LoadCredential`; it does not provision a token or access SQLite. The credential
is read only at startup and never copied to source, arguments, responses or logs.
There is no request logging. Startup emits one fixed success/stop class in source
check mode; runtime stdout/stderr are disabled. No diagnostic exposes raw errors.

Type=notify marks startup ready only after source contract, non-root rpi5 service
identity, peer file, credential, current catalog and activated socket validate.
Readiness does **not** prove a count was durably stored or future retention
cleanup succeeded: startup sends no event. Restart=no and bounded systemd trigger/
start rates avoid a service retry loop. Operator recovery is separately scoped.

## Source artifacts and installation mapping

| Repository source | Exact future target | Owner/mode |
| --- | --- | --- |
| `scripts/ausmalwiese_goatcounter_origin_v1.py` | `/usr/local/libexec/ausmalwiese-goatcounter-v1/origin-collector.py` | root:root 0755 |
| `ops/contracts/ausmalwiese-goatcounter-origin-v1.json` | same directory, `origin-contract.json` | root:root 0644 |
| Authorized metadata-derived binding | same directory, `origin-peer.json` | root:root 0644 |
| `ops/systemd/ausmalwiese-goatcounter-origin.socket` | `/etc/systemd/system/ausmalwiese-goatcounter-origin.socket` | root:root 0644 |
| `ops/systemd/ausmalwiese-goatcounter-origin.service` | `/etc/systemd/system/ausmalwiese-goatcounter-origin.service` | root:root 0644 |

Freeze SHA-256 for all four source artifacts from the final merged Git SHA before
any host dispatch. Existing target files/units/path conflicts must be absent;
unexpected pre-existing files are drift, not overwrite permission. The existing
executable directory and every ancestor must be root-managed and non-writable
by the service. No new account, package, credential or database is required.

Public-source validation (no host identity, credential or catalog read):

```sh
python3 scripts/ausmalwiese_goatcounter_origin_v1.py --check-contract \
  --contract ops/contracts/ausmalwiese-goatcounter-origin-v1.json
python3 tests/test-ausmalwiese-goatcounter-origin-v1.py -v
```

`--serve` is a runtime operation. It is not a read-only preflight and must not be
used outside the installed service under fresh exact authority.

## One future private rollout envelope (not authorization)

1. Bind final source SHA/artifact hashes, host `rpi5`, the two new unit names,
   existing `ausmalwiese-goatcounter-pageview.service`, exact application target
   `coloring-pages-public-rpi5`, expected baseline and stop-on-failure behavior.
   Use Codex SSH as requested by the owner. All previous installation/retention
   permissions are consumed. Obtain separate authority before runtime work.
2. In the same bounded preflight, collect only authorized identity/mode/hash/
   service/port/socket facts: existing service account/group, installed binary/
   old unit hashes, active private backend and old adapter, new paths absent,
   safe parents, available systemd directives, and the exact application peer
   UID/GID mapping. No full Docker inspection/environment, raw protected config,
   credentials, DB, logs or backup reads. Protected mapping metadata needs to be
   named explicitly in the future authorization; source USER 101 is insufficient.
3. Materialize only the mapped files after all checks pass. Reuse the existing
   systemd credential source without opening it in the installer. No changes to
   backend unit, database, CollectNothing or native 365-day retention.
4. Stop and disable the superseded private TCP pageview adapter once. Install
   the two new units, daemon-reload once, enable/start the new socket and service,
   and wait for Type=notify readiness. Starting socket alone is insufficient.
   No automatic rollback/retry/cleanup on any post-mutation failure.
5. Verify fixed hashes/owner/modes, active/enabled state and socket identity, that
   TCP 9193 is absent and the existing backend remains loopback-only on 9194.
   No count POST or public detail GET is needed for this private install. Publish
   a sanitized receipt with exact identities and explicit verification limits.

The parent directory remains root-owned; the service does not need write access
to it because systemd owns the socket lifecycle. A service restart does not require
remounting an inode. A future socket stop/start recreates the inode in the same
directory. Such lifecycle operations still require their own exact authority.

The app is not wired by this private rollout. Its final config/image/read-only
directory bind and verified supplementary group are a separate app-source/runtime
change; public counting must wait for the actual-flow privacy/notice decision and
protected reporting. Once wired, ordinary live detail GETs may write counts and
must not be described as read-only verification. The old browser PR #391 and
public pageview tunnel route are not fallback paths.

## Test evidence and limits

Unit/transport tests use temporary Unix sockets, synthetic catalog files and an
ephemeral loopback mock backend. They exercise strict wire acceptance, exact peer
UID/GID denial, duplicates/extra headers/pipeline, total receive deadline, catalog
replacement/failure, saturation/recovery, single backend attempt, redirect/timeout
and token-injection rejection. Activation metadata and systemd source parsing are
checked without starting a system service.

The GitHub-hosted interop workflow checks out the immutable coloring-pages #424
transport proof and runs its actual pinned Nginx against this actual collector.
Only the catalog and final backend transport are synthetic; the real peer check,
worker limit, parser and generated backend payload run. Nginx has no external
network, no production mounts and no credentials. The fixture still proves the
original-query and error-log suppression fixes, permission denial, socket
replacement and failure/conditional-response semantics. It does not prove RPi5
UID mappings, installed systemd behavior, live data storage or legal clearance.

Official references:
[systemd socket units](https://www.freedesktop.org/software/systemd/man/latest/systemd.socket.html),
[descriptor activation](https://www.freedesktop.org/software/systemd/man/latest/sd_listen_fds.html),
[Linux Unix sockets/SO_PEERCRED](https://man7.org/linux/man-pages/man7/unix.7.html),
[GoatCounter backend counting](https://www.goatcounter.com/help/backend).

## Final-response aggregate contract — #1586

Application source is pinned to [coloring-pages #636](https://github.com/rozkalnsandris/coloring-pages/pull/636), merge `238db8bff0f21b9bc02f3e644572b7bcbc9e2b6d`. Reuse the existing `Collector` socket peer authentication, worker bounds, catalog validation and one-attempt loopback sender, not a second service. The new `FinalResponseCollector` variant has no CLI, systemd, Nginx or production caller wiring. Both verified release prerequisites default to false; neither is controlled by a request. Existing v1 CLI, legacy protocol, service/socket contract and consent transport remain unchanged. No host files, settings, credentials or data are provisioned.

The candidate private stream protocol uses exact POST `/internal/origin-final-count` HTTP/1.0, the existing four fixed headers except bounded canonical Content-Length, and at most 512 bytes of ASCII JSON. Exactly ten fields: host, method, path, page_id, status, html, completed, eligible, source, country. The last three eligibility booleans must be true, status must be integer 200, method GET and host an exact public host. Duplicate keys, extra/missing fields, raw query, IP, User-Agent, cookie, malformed framing, unknown routes, hidden/unknown IDs, unapproved source or country drop without a count. Non-detail routes use an empty page_id. The catalog is revalidated by the existing cache; unknown dimensions use empty strings. The old mirror protocol is rejected by this variant.

**Trust boundary:** a reviewed authenticated post-response producer must observe final delivery/completion and actual content type/status, validate the original request query before emitting the normalized ID, exclude bots/prefetch/owner requests and provide only trusted coarse classifications. Boolean fields are peer assertions, not proof by themselves. A pre-response Nginx mirror cannot meet this requirement. Do not copy client-controlled classification headers into the envelope or use raw access logs. The caller must drop measurement without affecting page delivery. No such producer or trusted mapping is wired or proven by this PR.

The regenerated payload uses `no_sessions: true`, the distinct `/origin-request/` namespace and optional fixed ref/location labels exactly matching #636. It passes through the existing 150 ms bounded numeric loopback Count API transport at most once; no redirect, retry, raw request logging or spool. The reserved **candidate** vhost `goatcounter-origin.ausmalwiese.invalid` is not provisioned. Any future rollout must verify the separate aggregate-only GoatCounter site and its Collect=18 configuration, distinct site-bound count-only credential and protected stats reader. Never reuse the consent site's credential or mix series. HTTP 202 is acceptance, not proof of persistence. Counts represent eligible delivered origin HTML requests, not unique visitors or all pageviews; edge/browser cache hits remain unmeasured.

Dedicated CI pins the exact #636 contract files and checks every route, allowlist equality and generated payload parity. Synthetic Unix tests cover the default-disabled gate, peer filtering, malformed/oversized frames, status/completion, catalog, no retry and separate candidate target. Existing v1 interop remains in CI. Local focused tests passed on the exact new source/test blobs except the pinned cross-repository parity test, which is reserved for hosted CI. This is source-only; no real visitor events, live readiness, legal clearance, installed site identity or runtime authority established. Before any activation: review and implement the actual trusted post-response producer, bind site/credential and reporting, assess TDDDG/GDPR including existing denials/objections and update notice. No public activation or consent removal on merge.

## Private final-response Unix datagram — #1588

The coordinated coloring-pages source candidate generates a separate Nginx configuration that uses conditional post-response syslog datagrams, not the pre-response mirror. The proposed private path is `/run/ausmalwiese-pageview/origin-final.sock`. The current default application, existing collector CLI, units, socket and consent series are unchanged. No new service, socket or site has been provisioned.

`FinalDatagramCollector` reuses `final_payload`, catalog validation and the one-attempt sender interface from #1587. It accepts a bounded Linux Unix datagram socket, requires exact non-root peer UID/GID and enables SO_PASSCRED; each message is checked against kernel SCM_CREDENTIALS. Missing/duplicate credentials, unexpected ancillary data, truncation, wrong peers or disabled release prerequisites drop without a count. Unexpected received descriptors are closed. PID is checked but not stored. A strict fixed syslog envelope (local6.info, tag aw_origin, no hostname, maximum 512 bytes) is stripped; its timestamp is not forwarded. Duplicate/malformed JSON, invalid status/completion/route/catalog/source/country are rejected by the existing final-response contract. Only the normalized Count API body may reach the separately bound site sender. No retry, spool, response, raw request log or unbounded application queue. Kernel saturation or missing receiver may lose events.

The operator must later establish actual trusted socket ownership/permissions and container peer identity, including user-namespace mapping, before selecting this transport. Kernel credentials establish the local sending process, not the truth of client headers. The producer's exclusive ingress, replaced/validated country and client-address headers, complete current household exclusion, legal release and distinct aggregate-site credential all remain independent gates. The collector does not infer a site identity or grant authorization from flags. No production credential is loaded by the candidate adapter. The ordinary consent site and other Stats must remain unchanged.

Local synthetic tests ran on exact collector blob `1b702cebc8421456dfcb0dc8ecc65b70e3ec4d03` and test blob `6cc243352e497595eccb3033b33f6436df788344`: 12 passed, one pinned cross-repository test deferred to CI. Existing stream tests remain. The coloring-pages candidate (branch head before PR `a998d33c057f1f426bff8195447e274d3ddf0dd4`) pins the receiver at `e5c3ae60350e5afcb6b43e6e7cc88fba5d8c2ada` and exercises actual Nginx in an isolated hosted container; that proof is pending until CI succeeds. This is a technical source candidate, not an installed service, legal clearance, site provisioning or protected reporting integration. Do not deploy or remove consent based on this source merge.

## Current minimum page-only receiver — 2026-12-06 (NO-LIVE)

Supersedes optional source/country attribution in the historical final-response sections above. Application source baseline: [coloring-pages #640](https://github.com/rozkalnsandris/coloring-pages/pull/640), merge `ea86f540c8f4fb27a64abb75050a8bca258d4e13`, renderer blob `e073402d8ee21dd9963f6e7eb394490e19756435`. Its exact-main synthetic stock v2.7.0 and real Nginx/datagram workflow passed. Existing consent V1 remains unchanged.

The shared final-response parser now requires both compatibility fields source and country to be empty strings; any nonempty value, including previously allowed labels/countries, is rejected before the sender. Both dormant stream and datagram paths reuse this parser. Only canonical path and no_sessions=true enter the private API payload. No source/country allowlists, no additional visitor dimensions. Catalog validation, exact peer credentials, default-disabled gates, bounded one-attempt delivery, reserved separate vhost and old CLI remain unchanged. The reserved future site must be separately verified as CollectNothing=1 (all optional dimensions disabled), with an independent count-only site credential. This is a prerequisite, not a claim that the current consent site's configuration has changed.

Hosted parity fixture pins the exact #640 application source, checks every route/host with path-only payload and the actual final renderer's empty fields/no attribution extraction, plus rejection of nonempty values through the stream and datagram paths. Legacy interop remains untouched. Application CI still pins the earlier receiver blob for its real Nginx test; the revised receiver requires its own cross-repository re-pin before claiming a real combined Nginx proof with the new receiver. A focused local pre-commit test of the copied candidate payload function passed; full exact-source tests remain hosted CI. No real visitor traffic or production credential was used.

All four producer prerequisites, including prior_choice_transition_verified, remain required; receiver flags alone are not authorization. Historical consent/withdrawal scope, actual-flow legal basis and objection protection, exclusive ingress/peer mapping, separate site/credential and reporting remain unresolved release gates. No CLI/unit/runtime activation, notice change, service install, data, settings or LIVE authority in this source outcome. Owner declined external correspondence; no inquiry sent.

## Minimal final-response runtime wiring candidate — 2026-12-06 (NO-LIVE)

Application integration [coloring-pages #642](https://github.com/rozkalnsandris/coloring-pages/pull/642), exact main `031d49fa5c17ffd2a3649d66477efdbd4026fefb`: three push workflows SUCCESS including the pinned real Nginx/datagram proof and isolated stock v2.7.0. Receiver source blob `a15be76cb9994fd1bf68fcedf183cb88cae373c0` remains unchanged, so the existing application pin is still valid. This section adds a separate reviewed startup seam only, not a second activated production service.

Future exact install mapping (all absent or separately reviewed baseline; no overwrite):
- Both `scripts/ausmalwiese_goatcounter_origin_final_runtime_v1.py` and the unchanged `scripts/ausmalwiese_goatcounter_origin_v1.py` colocated by exact name under `/usr/local/libexec/ausmalwiese-goatcounter-v1/final-v1/`, root:root 0644, parent chain root-owned and non-group/world-writable.
- `ops/systemd/ausmalwiese-goatcounter-origin-final.{socket,service}` mapped by exact name to the systemd system unit directory. Socket path `/run/ausmalwiese-pageview/origin-final.sock`, 0660, existing pageview service UID/GID, root-owned non-writable parent, SO_PASSCRED set before admission. No automatic enablement stanza, no default receipt, no public listener, no automatic retry/restart. Requisite for existing backend deliberately does not start it. The service is bound to the socket lifecycle.
- Separate future credential source `/etc/ausmalwiese-goatcounter/origin-final-count-token`, installed only by separate authority, loaded by systemd under distinct name, never the consent/legacy token. The code only reads its systemd-provided copy after successful identity, release, catalog and activated socket checks. Both files/credential/receipt require actual authorized preflight; none are created here.

The operator must provide a root-owned regular file `final-v1/release.json` under the exact install root, bounded 4096 bytes, no group/world write or symlink. Exact keys: schema (ausmalwiese.origin-final-release.v1), site (goatcounter-origin.ausmalwiese.invalid), collect_nothing (integer 1), retention_days (integer 365), peer (existing strict origin-peer.v1 object with verified positive host-mapped uid/gid), application_sha (40 lowercase hex; actual reviewed application revision), evidence_sha256 (64 lowercase hex; digest of separately reviewed release evidence), and four literal true booleans: legal_release, verified_ingress, aggregate_site_verified, prior_choice_transition_verified. Unknown, missing, duplicate or wrong values fail closed. No deployable receipt example is shipped. Receipt checks are structure/admission checks, **not independent proof of truth**: only the separately authorized operator may materialize one after independent lawful prospective transition, notice/objection and actual-flow review, exclusive ingress/peer mapping, separate site settings and count-only credential verification, protected reporting and retention evidence. The application revision and evidence digest must be externally checked against actual evidence; the wrapper does not query the application or database. Do not equate root ownership or boolean values with legal clearance. #158 remains unresolved. If any evidence changes or is withdrawn, stop both socket and service under a fresh bounded authority before changing the receipt or resuming; no automatic re-enable.

The unit condition prevents default starts without the receipt; it is not a full receipt validator. The Python wrapper validates exact Linux/rpi5/ARM64 non-root service account/group, protected directory chain, root receipt, current catalog and exact systemd AF_UNIX datagram descriptor/path/owner/mode/credential passing, then reads only the separate credential and instantiates the already-tested FinalDatagramCollector and send_final_once. READY=1 indicates startup only, never persisted count, lawful release or correct backend settings. Backend delivery remains numeric loopback, one attempt, path-only no_sessions, no spool/logs. Kernel peer credentials do not establish external ingress trust. The old CLI, consent adapter, service, socket, existing site and series remain untouched. No host files, unit activation, app mounts, site, credentials, settings, DB, data, public notice or LIVE mutations. Do not run --serve or install/enable these units on merge.

Offline copied-wrapper release parser checks passed with a synthetic dependency stub; offline systemd parser passed with a harmless substituted ExecStart and synthetic backend unit. Full actual-module startup, adversarial gate, descriptor, unit and legacy/interop tests are required in GitHub CI. These do not prove installed permissions, real systemd activation, site/credential scope, reporting or release evidence.
