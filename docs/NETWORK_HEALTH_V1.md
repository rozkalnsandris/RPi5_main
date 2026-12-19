# Network Health v1 — RPi5-local symptom correlation (#1665)

Status: **SOURCE CANDIDATE. NO LIVE AUTHORITY.** This package renders configuration only. It adds one
small Blackbox Exporter service to the existing monitoring path, not another database, tunnel or app.
Prometheus retains samples on its existing storage. Per owner decision after #1666, there is no
Grafana dependency, dashboard, datasource lookup or UI change. Results are reviewed locally through
the existing Prometheus read-only HTTP API using RDC. Retention and unrelated monitoring remain unchanged.

## Measurements and interpretation

Each target is a separate Prometheus scrape every five seconds, with a four-second scrape timeout
and a three-second Blackbox probe deadline. All endpoints are IP literals to avoid accidental
dependency on AdGuard for the tests themselves. The fixed, ordinary query is `example.org.` A.
DNS success requires a NOERROR response containing a nonzero A answer, not merely a UDP reply.
Public DNS is an independent **plaintext comparison probe**, not a change to household resolver
configuration. Never probe actual client queries or a randomly generated flood of domains.

| Check | What failure suggests (not proves) |
| --- | --- |
| LAN gateway ICMP | Local wired path, gateway, probe permissions or ICMP response issue |
| WAN Cloudflare + Google ICMP | Possible WAN path problem if both fail while gateway succeeds; single-host ICMP loss alone is inconclusive |
| AdGuard UDP and TCP DNS | Local DNS service/path or upstream trouble; UDP-only versus TCP-only failure can help isolate transport |
| Public resolver UDP DNS | Independent public DNS connectivity comparison; can be blocked by policy even while internet works |
| Prometheus `up` | Exporter/scrape unavailable, including observation-path failure; not proof of network outage |

Time-align these rows with probe durations and existing memory/carrier metrics. A green local
DNS probe can be a cache hit, so it does not prove upstream health. A 5-second sampler can miss
a shorter outage. A complete monitoring or RPi5 outage leaves an observation gap, not an asserted
network failure. When reviewing results, never convert missing probe data into zero. Reject samples older than two
scrape intervals (10 seconds), instead of allowing Prometheus lookback to retain a misleading
healthy state during an observation gap.
The initial deployment is IPv4. Optional IPv6 uses an explicit pair of separately verified stable
ULA gateway/AdGuard targets and a functioning IPv6 monitoring network; it never falls back to IPv4.
Do not enable it for link-local-only gateway mappings or unverified connectivity.
This is a wired RPi5 observation, not an observation of individual Wi-Fi bands or devices.

## Source and binding procedure

`scripts/render-network-health.py` is an offline, stdout-only renderer. It accepts a strict private
JSON object via stdin and does not inspect the live host, call a network endpoint, or save anything.
Do not store actual bindings, rendered scrape targets, private logs, or configuration trees in Git. Synthetic test values in `tests/test-network-health.py` are not real
device addresses.

Required private keys: `gateway_ipv4`, `adguard_ipv4` (distinct RFC1918 addresses);
`monitoring_network` (existing trusted user-defined Docker network); `image_digest`
(verified ARM64 image/manifest SHA-256 digest for `prom/blackbox-exporter:v0.30.0`).
Optional `gateway_ipv6` and
`adguard_ipv6` must be supplied together, stable ULA only. A digest shape check is not provenance:
the later operator must resolve and verify the actual official release image and ARM64 support.

In a **separately approved** private staging directory, the owner supplies the binding and renders
all three files. The following illustrates the renderer only, not authorization or an installation
command. The binding is not echoed; arrange permissions so the non-root exporter can read only
the non-secret `blackbox.json` bind mount.

    python3 scripts/render-network-health.py blackbox < private-bindings.json > blackbox.json
    python3 scripts/render-network-health.py compose < private-bindings.json > compose.json
    python3 scripts/render-network-health.py scrape < private-bindings.json > scrape.json

JSON is valid YAML syntax for these configuration consumers. `scrape.json` is a fragment with
one scrape job, **not** replacement of the full existing Prometheus configuration.

## Later exact LIVE gate and bounded preflight

After the source is reviewed, merged and exact-main CI passes, request one explicitly scoped
LIVE authorization for the verified host, source SHA, target identities and exact mutations.
Do not infer protected configuration access or service reload rights from this document.
Before any host change:

1. Verify the current runtime and existing monitoring network, Docker ARM64 support, exact image
   digest, existing Prometheus job namespace, existing service/config ownership,
   resource headroom and existing retention. Do not copy raw configs or enumerate client identities
   to GitHub. Refuse default/host network, ambiguous or non-monitoring network, inaccessible
   endpoints, collisions, untrusted participants or inadequate memory. Do not create a new network,
   publish a port, change firewall/DNS or bypass restrictions to make a probe pass.
2. Stage privately; validate generated Compose using the installed Compose parser; validate
   Blackbox's mounted file with the exact image's `--config.check`, then validate actual mount
   readability and ICMP permission. The service runs as UID/GID 65534, drops all capabilities,
   uses container-local ping_group_range, read-only filesystem, 64 MiB ceiling and fixed PID/CPU
   bounds. If the kernel/container fails this least-privilege ICMP configuration, STOP; do not
   add capabilities or use privileged/host networking as an unapproved workaround.
3. Independently validate the existing Prometheus configuration plus *only* the new scrape job
   with the installed version's `promtool check config` before the precisely authorized apply/reload.
   Preserve unrelated jobs, storage and retention. Keep private exact predecessor fingerprints and
   separately authorized reversible backup/restore procedure; no raw configurations in Git.
   Confirm that the exporter endpoint is reachable solely within the approved trusted network.
   It accepts target parameters, so never expose it to LAN clients or the internet. Abort rather
   than attach it to a network with untrusted peers. No Grafana credentials, queries or changes.
4. Only under exact authority start the single exporter and apply the one scrape job.
   Validate `up=1` and `probe_success=1` for each expected probe, compare direct harmless DNS
   from the host, verify sampled durations, missing-data behavior, healthy existing monitoring,
   memory within its cap and absence of public ports. Treat a failed/ambiguous check as STOP with
   public-safe evidence; no automatic retry, cleanup, rollback, forced outage or widening.
   Observe a representative 24-hour window before claiming improvement. No changes to household
   DNS, router or backup retention are part of this deployment.

The seven offline regression tests validate JSON structure, target mapping, strict binding,
metric allowlisting and the collection-only CLI. They do not prove the pinned binary, installed
topology, exporter runtime or 24-hour monitor has been verified. Those remain preflight and
postflight gates.

## Read results locally (no UI)

Use GET `/api/v1/query_range` on the existing local Prometheus endpoint with explicit Unix start
and end times, `step=5s`, `timeout=5s`, and query windows no larger than 30 minutes initially.
Do not export all raw time series, expose Prometheus publicly, or create a separate database.
Only query this job (and explicitly approved host context, if available). These are PromQL
expressions for separate requests:

```promql
up{job="network-health"} and (time() - timestamp(up{job="network-health"}) <= 10)
```

```promql
(probe_success{job="network-health"} and (time() - timestamp(probe_success{job="network-health"}) <= 10)) and on(job,check) (up{job="network-health"} == 1 and (time() - timestamp(up{job="network-health"}) <= 10))
```

```promql
(probe_duration_seconds{job="network-health"} and (time() - timestamp(probe_duration_seconds{job="network-health"}) <= 10)) and on(job,check) (up{job="network-health"} == 1 and (time() - timestamp(up{job="network-health"}) <= 10))
```

Look for coinciding failures by check label; identify scrape failures separately. A missing
observation is unknown, not a confirmed outage or a successful probe. Report intervals and
patterns, rather than raw target addresses or client identities. The actual retained duration
is limited by the existing time and size retention policies.

## Official references

- https://github.com/prometheus/blackbox_exporter/releases/tag/v0.30.0
- https://github.com/prometheus/blackbox_exporter/blob/master/CONFIGURATION.md
- https://github.com/prometheus/blackbox_exporter#permissions
- https://prometheus.io/docs/guides/multi-target-exporter/
- https://prometheus.io/docs/prometheus/latest/storage/
- https://prometheus.io/docs/prometheus/latest/querying/basics/#staleness
- https://prometheus.io/docs/prometheus/latest/command-line/promtool/
- https://prometheus.io/docs/prometheus/latest/querying/api/#range-queries
