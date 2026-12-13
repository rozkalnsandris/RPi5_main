# Canonical ingress registry v1

Status: **source policy only**  
Roadmap: `RPi5_main#60`  
Implementation: `RPi5_main#814`  
Machine contract: `ops/contracts/ingress-registry-v1.json`

## Weather retirement — 2026-12-13

The owner confirmed removal of the exact Weather Cloudflare route/DNS entry in #1615. Public A lookups returned NXDOMAIN from Cloudflare and Google resolvers. Weather is no longer an active ingress service or host probe target. All remaining hostname policy and service entries are unchanged. Any reappearing Weather Tunnel route is unclassified drift; this is not authority to change Cloudflare. Historical Weather descriptions below refer to the earlier active deployment, not current policy. No protected Cloudflare readback is claimed.

## Purpose

This contract gives `RPi5_main` one public-safe source registry for externally meaningful RPi5 ingress services. Every registered service has exactly one zone:

- `PUBLIC` — anonymous external access is intentional and Cloudflare Access must not be required.
- `ADMIN` — administrator access is required and the Access class is distinct from PRIVATE.
- `PRIVATE` — non-public application access is required and the Access class is distinct from ADMIN.

The registry is designed for later drift comparison. It records source policy and dated evidence classes; it is not a live inventory.

## Runtime-state boundary

`current_origin_class` means the latest accepted source or dated historical evidence classification available to the registry. It never means “observed on the host now”.

Every entry therefore carries `last_verified_evidence.runtime_current=false`. A future host/Cloudflare audit must collect fresh read-only evidence before making any statement about the current running listener, route, firewall, Access policy, container or service state.

Merging this source:

- does not prove current Cloudflare or RPi5 runtime state;
- does not authorize Cloudflare, Tunnel, DNS, firewall, Docker, systemd or bind/listener mutation;
- does not authorize protected-runtime access, credentials, secrets or permission changes;
- does not authorize Home Assistant configuration import/deploy;
- does not remediate drift.

Any remediation remains a separate exact owner-gated LIVE action.

## Origin classes

The machine contract uses only public-safe origin classes:

- `loopback`
- `lan`
- `other`
- `unknown`

No private IP address or internal origin port is stored in the registry. Historical V18 evidence remains referenced by document path rather than copied into this contract.

`desired_origin_class` is policy intent. It is not an instruction to mutate production.

## Ownership

Each service records two different owners:

- `runtime_owner` — the repository responsible for RPi5 host/runtime integration;
- `repository_owner` — the application/configuration repository that owns the service-level source.

The shared Cloudflare Tunnel lifecycle remains owned by `RPi5_main`.

`weather.rozkalns.net` is registered by #911 as the existing Weather PUBLIC runtime owned at the application layer by `rozkalnsandris/rozkalns_weather`. Its `desired_origin_class` is `loopback`, while `current_origin_class` remains `unknown`: the first Phase 7 audit proved the Tunnel hostname exists but did not emit or establish its exact route coordinate. Cloudflare documents same-host published applications as public-hostname mappings to local services such as `localhost`, so loopback is the reviewed target for this host-local connector model. The Weather Compose source at `15d4ce929b442c322a859161501e1db7ae857ed2` publishes its web port without an explicit host IP; Docker Compose documents that an omitted `host_ip` binds to all interfaces. That broad source publish is therefore evidence for a remediation gap, not permission to weaken the desired loopback policy.

Official references:
- https://developers.cloudflare.com/tunnel/get-started/
- https://developers.cloudflare.com/tunnel/concepts/routing/
- https://docs.docker.com/reference/compose-file/services/#ports

`coloring.rozkalns.net` is registered as a PUBLIC, loopback-only Coloring Pages target owned at the application layer by `rozkalnsandris/coloring-pages`. The Tunnel route now exists, but fresh read-only Access evidence shows that the account's `*.rozkalns.net` self-hosted application captures the hostname. Anonymous PUBLIC acceptance therefore remains incomplete until a separately authorized LIVE change installs a more-specific exact-hostname public exception and external anonymous verification passes.

## Access and LAN break-glass

`access_class` is one of `NONE`, `ADMIN`, or `PRIVATE`.

Invariants:

- PUBLIC => `access_required=false`, `access_class=NONE`, LAN break-glass forbidden. PUBLIC normally has no Access application, but when an existing broader wildcard application captures the hostname, the narrowly scoped exception is an exact-hostname Access application whose only policy is `Bypass` for `Everyone`; this preserves anonymous access without weakening the wildcard for unrelated hostnames.
- ADMIN => `access_required=true`, `access_class=ADMIN`.
- PRIVATE => `access_required=true`, `access_class=PRIVATE`.
- ADMIN and PRIVATE are never interchangeable.
- LAN break-glass is explicit: `required`, `allowed`, or `forbidden`.

The ADMIN services that retain LAN recovery semantics do so intentionally; this is not a blanket rule to expose all ADMIN services on LAN.

For `coloring.rozkalns.net`, source policy uses `access_application_scope=exact-public-bypass`. This is a conflict-resolution scope, not authentication: the exact application must outrank the broader `*.rozkalns.net` Access application, must contain only the anonymous `Bypass` policy, and must not introduce identity, device-posture, service-token, or LAN-bypass requirements. Removing or widening the existing wildcard is explicitly not part of this remediation.

## #60 coverage and supersession

The registry covers every service named by #60 plus later reviewed RPi5-hosted services such as the RPi5 Dashboard, Coloring Pages and the Weather public runtime.

One historical naming conflict is resolved explicitly: #60 called the Hermes application a PRIVATE service, while the newer desired-state contract `ops/contracts/cloudflare-hostname-policy.yaml` classifies `hermes.rozkalns.net` as ADMIN. Registry v1 follows the newer source policy and keeps the #60 name as a `roadmap_alias` so coverage is explicit rather than silently dropping the old roadmap item.

`control.rozkalns.net` is intentionally excluded from this RPi5 ingress registry because its runtime is a Cloudflare Worker, not an RPi5-hosted origin. Its source policy remains in `ops/contracts/cloudflare-hostname-policy.yaml`.

## Ausmalwiese ADMIN publisher

`admin.ausmalwiese.de` is the owner-approved canonical hostname for the Ausmalwiese ADMIN ZIP publisher introduced by #1149 and registered by #1151. It is an `ADMIN` service with a loopback-only origin, `access_class=ADMIN`, exact-owner Access scope, and forbidden LAN break-glass.

Bounded LIVE evidence collected on 2026-10-21 after the separately authorized cutover established the exact-host Access application, protected shared-Tunnel route, proxied DNS record, anonymous Cloudflare Access challenge, continued anonymous public-site availability, and healthy local ADMIN loopback origin. The hostname policy therefore records `audit_route_presence: present`.

Ingress-registry v1 still keeps `last_verified_evidence.runtime_current=false`: the registry is source policy plus dated evidence, not a continuously refreshed live inventory. The latest evidence reference identifies the cutover/post-verify event without embedding private Cloudflare identifiers. Owner-authenticated browser login remains unverified because the accepted post-verify scope explicitly forbade login. Source merge does not create or modify DNS, Tunnel routes, Access applications or policies.

## Validation

`tests/test-ingress-registry-v1.py` enforces:

- schema and non-authorizing source semantics;
- unique service IDs and hostnames;
- exact #60 service coverage;
- zone/Access/LAN break-glass invariants;
- ADMIN/PRIVATE separation;
- origin-class enums;
- explicit runtime/repository ownership;
- alignment with the existing hostname policy;
- absence of private RFC1918/loopback coordinates and forbidden secret/credential surfaces.

The test is part of `make test` / `make validate`.

## Phase transition

This source outcome is the Phase 2 implementation for #60. Phase 2 becomes **COMPLETE only after** the canonical PR is merged and #60 continuity is updated against the exact merged SHA. Phase 3+ remain unselected and require their own fresh scope and, where applicable, separate LIVE authority.