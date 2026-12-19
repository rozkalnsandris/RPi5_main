# Network Health v1 — standalone RPi5 collector (#1665)

Status: **SOURCE CANDIDATE. NO LIVE AUTHORITY.** Owner changed the implementation
after #1666/#1667; neither previous Blackbox candidate was deployed. The shared
Docker network is unsuitable for an arbitrary-target exporter. This source
supersedes the old renderer: one small Python process, one private SQLite DB,
one systemd service. No changes to Docker, Prometheus, Grafana, AdGuard, router,
firewall, ports, tunnels or existing databases. No additional packages.

## What is collected

Six independent IPv4 probes start together on a five-second monotonic cadence.
Each subprocess has a three-second deadline; missed cycles are not backfilled.

| Check | Possible meaning of failure |
| --- | --- |
| LAN gateway ICMP | Wired LAN, gateway or ICMP response |
| WAN Cloudflare and Google ICMP | Both failing with gateway healthy may indicate WAN trouble |
| Local AdGuard UDP and TCP DNS | Local DNS/path or upstream trouble |
| Public resolver UDP DNS | Independent public DNS comparison, possibly blocked by policy |

DNS uses a fixed ordinary A query for example.org. No actual household queries or
client identities are read. UDP does not fall back to TCP. A returned nonzero A
answer with NOERROR and no truncation counts as success. A cache hit can mask
upstream trouble; individual ICMP targets can ignore requests. IPv6 and per-device
Wi-Fi measurement are outside v1. A wired probe can miss very short stalls and
cannot directly establish what happened to any individual wireless device.

Records contain Unix UTC milliseconds at sample start, six statuses (1 OK,
0 observed failure, NULL local/tool error) and six elapsed times in milliseconds
(including subprocess overhead; not pure RTT). No addresses, raw DNS responses
or payloads in the DB. Monitoring shutdown leaves a gap, never synthesized
success or failure.

## Local storage and resource bounds

- /var/lib/network-health/health.sqlite3, private owner directory, one row per cycle.
- 15 days / 259,200 rows maximum, oldest records removed during writes.
  SQLite reuses freed pages; the file need not shrink on every deletion.
- Main SQLite file bounded to 64 MiB (4 KiB pages); transient rollback journal
  and filesystem metadata require additional headroom. Reserve at least 256 MiB.
- DELETE journal, FULL synchronous transactions, bounded 1 MiB SQLite cache.
- Non-root andris account, no new privileges or capabilities; 96 MiB memory,
  32 tasks and 25% of one CPU maximum. Only network-health service is changed.
- No listener or web UI; report uses SQLite mode=ro and query_only.

## Exact later LIVE preflight and procedure

Source work neither installs nor starts anything. After reviewed merge and exact
main CI, use one separately authorized host operation. Verify rpi5/ARM64, source
SHA, exact current absence of this service, files and DB, disk/memory headroom,
and existing /usr/bin/python3 with sqlite3, /usr/bin/ping, /usr/bin/dig and systemd.
Do not install missing dependencies or change ping_group_range, capabilities,
sudoers, firewall or DNS to make a check pass. Verify the actual mounted wired
route, RPi5 AdGuard LAN address and access to UDP/TCP DNS without raw protected
config or secrets. Both private IPv4 addresses must be distinct RFC1918 addresses.
Verify the unprivileged ping mechanism under no-new-privileges and empty capability
bounding set; do not broaden service privilege if incompatible.

One bounded authorized operation installs the reviewed script to
/opt/network-health/network-health.py (root owned, read-only to service), unit
to /etc/systemd/system/network-health.service, and private JSON binding to
/etc/network-health/bindings.json (root:andris, 0640, with traversable parent;
no secret or real binding in Git). JSON keys are gateway_ipv4 and adguard_ipv4.
Use a privately staged compatibility check as the service user; the check
command issues only the six probes and returns 2 for a local/tool error, no DB
writes. A zero status for a probe is a real observation, not successful connectivity.
Validate the unit with systemd-analyze verify and Python syntax before enabling
only this service. systemd creates the private StateDirectory as the service user.
Start/enable only after all checks pass. No changes to any other service. Verify
two or more complete cycles approximately five seconds apart, per-check results,
no unknown local/tool statuses, database permissions/size, healthy existing
services and actual resource use. If anything is failed or ambiguous, preserve
sanitized evidence and STOP; no automatic operator retry, cleanup or rollback.
Normal runtime restart-on-failure is bounded by the unit's start limit.

## Review through RDC, no Grafana

After separately authorized deployment, run the report command locally as the
database owner (no credential, UI, or network endpoint required):

    python3 -B /opt/network-health/network-health.py report --hours 24

The command only opens the existing dedicated database read-only. It returns
observed cycle count, first/last timestamp, latest sample age, per-check
success/failure/unknown totals, maximum elapsed time and up to 100 recent
problem cycles. Long gaps between timestamps are counted separately; a missing
beginning or end of the observation window is not a measured outage. Use epoch
timestamps to correlate user-observed stalls; clock corrections can also create
gaps or duplicate timestamps. Report only fixed labels, time intervals and
aggregates; no other application data access. The window is bounded to 1–24 hours
per query. Observe representative 24 hours before asserting improvement.

## References

- https://docs.python.org/3/library/sqlite3.html
- https://www.sqlite.org/pragma.html#pragma_max_page_count
- https://www.sqlite.org/pragma.html#pragma_journal_mode
- https://bind9.readthedocs.io/en/stable/manpages.html#dig-dns-lookup-utility
- https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
