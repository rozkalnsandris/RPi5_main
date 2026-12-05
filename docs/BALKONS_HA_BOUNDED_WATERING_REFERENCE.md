# HA single-request watering — inhibited native reference (#1565)

**SOURCE ONLY. Do not install, import, enable or execute.** This replaces
the historical ticket/offer/start reference from #1556/#1558/#1560
(PR #1561); its historical source and tests remain in Git history.
No deployed HA, Telegram, legacy scheduler or dry-run changes.

## Source binding

- ESP32 #79 / PR #81, merged source
  `98538aef63b2da14e3f0e90efb75f5c64c2d1f7e`:
  `docs/LOCAL_WATERING_CONTROLLER.md`. Exact PR head passed CI.
  Source identity is not installed firmware or physical evidence.
- Reference: `ops/homeassistant/balkons-watering-bounded-reference.yaml`.
  Existing source-only script and schedule identifiers remain; no new service,
  notification route or parallel reference. Five literal false gates remain:
  start entry, runtime identity/exclusive publisher, separate source release,
  STOP entry and scheduler. Arm defaults OFF, schedule disabled.
  Firmware additionally has `kLocalReleaseApproved = false`.

## One request, one decision owner

HA owns schedule (11:00 Europe/Berlin) and frost policy. It requests daily
forecasts from weather.forecast_home. Current temperature and one valid
daily low for every local date intersecting the next 24 hours must be
finite and strictly above 2 C, in Celsius. Missing, duplicate, malformed
or unavailable forecast evidence blocks. DST conversion uses actual elapsed
86400 seconds and local dates. This is not proof that provider data is fresh.

The single-mode reference captures the arm generation before the forecast,
then checks the same arm generation, local day, timezone, 11:00 minute,
under 30 seconds elapsed, current temperature and software pump OFF.
It forms one exact prefixed timestamp string, at most two seconds old at
the final HA check. The only proposed start publish is QoS0, non-retained,
on the existing command topic. No ticket, reply mailbox, wait, ACK,
repeat, extension or fallback. QoS0 intentionally permits loss; a
missing outcome never authorizes another request. HA checks are not atomic
with MQTT dispatch and timestamps do not authenticate publishers.

ESP32 owns the fresh complete ten-sensor scan, moisture thresholds,
durable one-attempt-per-local-day reservation, request age/epoch and
45-second scan-start cutoff. HA no longer consumes retained moisture
or sets the HA day helper in this reference. No automatically cleared
pending latch or rearm; the device day marker is the admission owner.
Existing dry-run and existing helper remain untouched for legacy evidence.
Firmware STOP latches until reset; first verified local day after every
boot is blocked. NVS bootstrap is not implemented or authorized.

The independent reference STOP is also inhibited. Its proposed sequence
disarms, cancels the start script, then sends one non-retained QoS1 OFF.
The first two actions allow supported service errors so that a local
readback failure does not gate OFF. QoS1 may redeliver OFF. No automatic
ON or OFF application retry. A lost OFF, hung service or already queued
request is not proof of cancellation. Do not rearm on ambiguity. Existing
live STOP paths stay unchanged; all-entry cancellation still needs review.

## Release prerequisites — still blocked

- Actual device/artifact identity; reviewed clock synchronization, rollback
  and NVS bootstrap/power-loss/reset tests; independent physical cutoff
  and isolated evidence under ESP32 #75/#2, sensor calibration and wiring.
- Exact HA Core/transport behavior, weather coverage and source freshness,
  loss/delay/replay and STOP races, including STOP lost before request,
  exclusive start publisher and sole scheduler. No overlapping legacy
  and new schedules. Retire obsolete HA discovery ON control and migrate
  all existing STOP/Telegram paths only in a separately reviewed release.
- Existing software pump status is not independent physical feedback.
  Do not remove hard inhibits or enable helpers as a shortcut. Separate
  exact owner authorization is needed for any device/HA/runtime change.

## Offline evidence

The existing balcony CI entry `tests/test-balkons-ha-bounded-reference.py`
now checks the replacement YAML: all five hard guards, exact publish
count and flags, no obsolete protocol/day/sensor logic, STOP ordering,
weather/frost and missing/duplicate coverage, freshness, arm generation,
pump state, time window and DST. Four local unittest cases passed on the
exact YAML and Python blobs before commit; HA APIs are synthetic.
No real HA Core, broker, device or physical timing was exercised.

Official Home Assistant references:
- https://www.home-assistant.io/actions/weather.get_forecasts/
- https://www.home-assistant.io/actions/mqtt.publish/
- https://www.home-assistant.io/docs/script/
- https://www.home-assistant.io/actions/script.turn_off/

Keep both firmware and HA inhibited pending independently reviewed release.
