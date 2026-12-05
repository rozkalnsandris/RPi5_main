# Local Home Assistant administration via RDC (#1567)

**Source-only. Not installed or authorized for runtime use.** One local on-demand client, no permanent daemon, no new LAN listener, no Lenovo or Opera dependency after owner bootstrap. The previous loopback probe reached HA (frontend HTTP 200, unauthenticated API HTTP 401); neither current Core version nor authenticated access has been established. This client is not a permission boundary by itself.

## Transport and operation contract

`ops/lib/ha_admin_api.py` combines direct loopback HTTP REST with the synchronous WebSocket client. It refuses redirects, proxies, arbitrary CLI URLs, unknown registry operations, mismatched response IDs, non-admin/owner identities, unexpected schemas and version drift for version-sensitive operations. Responses are projected to recognized status/date/count/preview fields, not returned raw. The 1 MiB response cap, per-I/O timeout and process alarm bound the ordinary invocation; timeout after dispatch is uncertainty, not proof of cancellation. No automatic replay, rollback, cleanup or reconnect. Python >=3.10, PyYAML 6.0.3 and websockets 16.0 are the reviewed test dependencies; use a separately verified isolated runtime, not ad hoc package changes.

Offline description (no token, no network):
```bash
python3 ops/lib/ha_admin_api.py probe --source "$(git rev-parse HEAD)"
```
This produces a source/operation/request-bound plan digest. The digest is **not** owner authorization or an independent checkout-integrity proof. Before any real request a separately approved trusted launcher must verify exact immutable source, module/YAML blobs, dependency provenance, origin and applicable fresh owner authority; require a matching digest, and pass an inherited private pipe on FD 3 only. No raw bearer, response, identity or exception output. The transport does not discover credential files or accept token argv/env options.

Initial CLI registry:
- `probe`: authenticated REST health plus WebSocket Core version and dedicated non-owner administrator check.
- `pump-state`, `dry-run-state`, `attempt-marker`, `telegram-notification-state`, `telegram-commands-state`: exact entity state projections. Automation IDs are historical candidate bindings, not current live evidence; missing/mismatched IDs block.
- `mqtt-entries`, `date-helpers`: version-pinned WebSocket metadata counts.
- `dry-run-config-match`: compare exact existing dry-run script with the reviewed public source internally, return boolean only. Unexpected configuration or normalization is a block, not a reason to expose raw YAML or weaken comparison.
- `dry-run-once`: LIVE classification even though reviewed script has no watering action. Require the exact config and script/pump software OFF before and after the single call; project the diagnostic response only. No execution under #1567. Require an exclusive owner-controlled window with no concurrent config change or scheduler execution; comparison is not an atomic lock. No physical OFF assertion. Never treat a preview as a watering permit.

The transport supports reviewed REST writes and WebSocket commands as well as reads. Extend the single source registry for the actual requested operation: exact method, endpoint/command, target, payload, source, applicable reviewed version, risk class, baseline/verification and safe projection; review the target-specific API semantics and side effects before authorizing that operation. For example, Core's script and automation config REST endpoints may save and reload configuration, helper storage commands change objects, and config_entries/update may reload integrations. A generic HTTP success is not a verified postcondition. The tests exercise synthetic script/automation/helper/integration write descriptors only. No such speculative production write is registered or permitted. No raw config dumping, credentials/auth changes, arbitrary template/events, generic service dispatch or unrestricted terminal API proxy. Full HA admin credentials are broad; reviewed operation scope and external authority remain mandatory. Some frontend features use version-sensitive or unsupported interfaces; do not promise every UI action can be reproduced without verification.

## Owner-controlled credential bootstrap — separate decision required

See [the source-only one-shot launcher and custody package](HA_ADMIN_CREDENTIAL_LAUNCHER.md) (#1569) for the concrete successor design and remaining installation/provisioning gates. The proposal below is historical design context, not a second implementation.

Reuse the established concept of encrypted systemd credentials (#925), but **never** reuse, inspect, decrypt or extract the existing bot/Hermes/browser credentials. Prefer a new dedicated HA administrator (not the owner account), an individually revocable long-lived access token created by the owner from that account's authenticated profile, and a one-time transfer directly into approved protected local custody. Do not copy the token into chat, Git, screenshots, clipboard automation, argv, shell history, environment, RDC output or logs. If a safe private input channel is unavailable, stop before token creation. The owner should retain independent HA access to revoke this token and remove the dedicated account if needed.

Proposed custody (not installed): a separately reviewed root-owned on-demand launcher, distinct unprivileged Unix execution identity and encrypted systemd credential bound to that operation's transient invocation; pass only an inherited anonymous pipe to the exact reviewed client. No persistent service, generic sudo, arbitrary command/payload injection, or broadened permissions. A 0600 file readable by the RDC Unix identity is not isolation from that identity. Review actual systemd credential support, account/permissions, trusted launcher ownership, dependency isolation, disable core dumps/debugging, output filtering, exact source and one-shot authorization/revocation design before provisioning. No credential file discovery or OS mutation under #1567. If the owner elects a different approved existing custody facility, prove equivalent boundaries first. There is no working authenticated launcher yet.

First authorized runtime gate: install and provision only the separately reviewed exact launcher/identity/credential under explicit owner authority; perform one `probe` using the matching immutable plan, verify dedicated non-owner administrator and actual Core version plus REST health. No service call, helper write, HA configuration, reboot, MQTT or pump action. The credential is administrative even for the first probe. Do not reuse the bootstrap authority for any future write. The initial version-specific interfaces are reviewed against Core 2026.11.0, not asserted compatible with a different installed release. Revalidate and update their review bindings if different. On auth or identity ambiguity, no automatic retry/revocation; report safe evidence and obtain a new recovery decision.

## Validation and sources

Run `python3 tests/test-ha-admin-api.py` in the offline test environment. All requests in the focused tests are synthetic mock transports/ephemeral loopback test servers; they never connect to HA. Tests cover authentication and correlation, malformed inputs, redirects, source-plan binding, output projection, preconditions, version drift and no replay after uncertain results. Existing dry-run and watering reference tests remain unchanged. The source does not prove a running HA version, auth, any configuration write, or actuator safety.

- [HA REST API](https://developers.home-assistant.io/docs/api/rest/)
- [HA WebSocket API](https://developers.home-assistant.io/docs/api/websocket/)
- [HA authentication](https://developers.home-assistant.io/docs/auth_api/) and [permissions](https://developers.home-assistant.io/docs/auth_permissions/)
- Core 2026.11.0 [auth](https://github.com/home-assistant/core/blob/2026.11.0/homeassistant/components/auth/__init__.py), [config view](https://github.com/home-assistant/core/blob/2026.11.0/homeassistant/components/config/view.py), [scripts](https://github.com/home-assistant/core/blob/2026.11.0/homeassistant/components/config/script.py), [automations](https://github.com/home-assistant/core/blob/2026.11.0/homeassistant/components/config/automation.py), [config entries](https://github.com/home-assistant/core/blob/2026.11.0/homeassistant/components/config/config_entries.py).
- [websockets 16.0 synchronous client](https://websockets.readthedocs.io/en/16.0/reference/sync/client.html)

No watering migration, #1566 inhibit release, live account, token, permission, launcher or HA changes are authorized by this source PR.
