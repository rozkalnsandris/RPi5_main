# Coordinated production replacement v2 — draft integration

Tracking #1657 and rozkalnsandris/coloring-pages#676; application counterpart
[PR #678](https://github.com/rozkalnsandris/coloring-pages/pull/678) at exact head
`64076e50b97d6f14075fedcd9295da759c838d90`. RPi baseline
`271eff38e3e1b891502817d1c66c91ec4a7ee17c`. Do not merge either independently
or regard this draft as production enablement.

## Implemented host/image boundary
- Fixed, root-controlled runtime pin /etc/coloring-pages-replacement/runtime-v2.json
  (canonical JSON, root-owned mode 0644; no creation by source or ADMIN).
  Image must be installed locally as the exact GHCR immutable digest, linux/arm64,
  counterpart source aggregate and exact reviewed Pillow version. No tag fallback,
  Docker pull, host Pillow install, configurable content root or network access.
- Host and container independently verify the same existing publication-lock
  inode/UID/GID. Host dispatch checks the durable DISPATCH_INTENT and external
  prefix under the real lock, then releases it so the one-shot image independently
  reacquires it. The caller must validate all participants before entering this path.
- A token-scoped constrained container is admitted only after the name is absent.
  A successful Docker client exit is insufficient without separate absence of
  that exact container. Uncertain exit/timeout leaves the reservation unresolved;
  no kill, cleanup, relaunch or retry. Derivation uses the same pinned image with
  no content mount and checks exact returned role identities.
- External checkpoint is /var/lib/coloring-pages-replacement/checkpoint.json,
  in a pre-provisioned 0700 operator directory under a root-owned parent. It has
  no initializer or recovery path. After independent prospective terminal
  validation under the existing lock, persist the next prefix and terminal record
  hash before releasing the reservation. A failed/interrupted checkpoint write
  or release fails closed. An empty initial prefix requires separately reviewed
  initialization and proof that all retained roots are empty.

## Remaining required before Ready

This commit does **not** wire a production backend into the protected ADMIN
routes. Existing ADMIN replacement remains disabled at the real content root.
Complete the same existing coordinator rather than introducing a different
writer or backup system:

1. Bind real ADMIN confirmation, sealed request evidence, independent retained
   v2 verification, exact catalogue delta, sitemap and actual HTTP/browser
   verification to the runtime boundary above, including the prospective release
   check and exact external checkpoint. The private core or fixture adapter must
   not be called directly at the production root.
2. Resolve and independently prove complete participant guard/exclusion and
   installed ADMIN/legacy/other writer source drift. Every ordinary writer must
   respect the active durable reservation, not merely the flock during the
   worker process. Any ambiguous installed or scheduled entrypoint blocks
   activation. Preserve archived/missing-history refusal.
3. Extend the existing serialized encrypted backup core under maintenance ->
   backup -> publication lock ordering to include actual content/state and the
   external checkpoint with independent byte/mode inventory and restore
   verification. No alternative backup architecture. Validate bounded behavior
   and complete restore acceptance in a disposable environment. Neither backup
   nor restore is authorized against the host now.
4. Full joint isolated protected ADMIN auth/Origin/Fetch Metadata/CSRF, desktop
   and mobile UI, exact writer/consumer/print/ZIP/browser QA, serialized encrypted
   backup/restore and regression tests. The added transport tests and exact
   counterpart source hash assertion are necessary but not a replacement for
   this acceptance. Existing #1653 and #1655 acceptance stays unchanged.

Actual image digest/ARM and lock proof, participant inventory, external
checkpoint initialization, installed operator, real backup/restore and LIVE
evidence remain unverified. No activation, deployment, source pin replacement
on the host, production data changes or rollback provided here.
