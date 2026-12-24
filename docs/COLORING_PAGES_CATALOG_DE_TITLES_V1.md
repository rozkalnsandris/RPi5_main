# Coloring Pages catalogue German title fixes v1

## Purpose

Owner-approved one-shot correction of German catalogue titles in the ADMIN
catalogue (`/srv/coloring-pages-content/public/catalog.json`): 82 titles
whose umlauts were stored transliterated (`Schaeferhund`, `Zaehlen`,
`Weihnachtsanhaenger`, ...) regain proper ä/ö/ü/ß spelling, and the two
records titled simply `Faultier` are renamed to distinguish them
(`7449265` → `Faultier hängt an einem Ast`, `3822214` →
`Kleines Faultier an einem Ast`). Approved by the owner on 2026-12-25 in
the homepage-review chat. Only the `title` field of the 84 pinned records
changes; slugs, URLs, categories, topics and `translations` are untouched,
and the file is written in the ADMIN's own serialization
(`json.dumps(records, ensure_ascii=False, indent=2)` + final LF), so the
change round-trips through later ADMIN operations unchanged.

## Files

| Role | Source (this repo) | Installed |
| --- | --- | --- |
| Merger | `ops/bin/coloring-pages-catalog-de-titles` | `/usr/local/bin/coloring-pages-catalog-de-titles` (root:root 0755) |
| Fixes data | `ops/vendor/coloring-pages-de-title-fixes.json` | `/usr/local/share/coloring-pages/de-title-fixes.json` (root:root 0444) |
| Installer | `scripts/install-coloring-pages-catalog-de-titles-v1.py` | — (run from the verified checkout) |

The fixes data maps each activity ID to `{"expected_old", "new"}`. The
merger blocks the whole run if any targeted record's live title differs
from both values, so a catalogue that has drifted from the reviewed
snapshot is never partially rewritten. The installer is first-install-only
and verifies the source checkout (the muse-work clone, per the owner's
GitHub routing decision) is clean and at the exact `--expected-rpi5-main-sha`,
with every installed byte taken from that commit's blobs.

## Guards

Same posture as the catalogue translations merger: runs only as user
`andris`, never root; takes the shared Drive-ingest lock
(`/srv/coloring-pages-content/state/drive-ingest/.lock`) for the whole run
and fails closed while it is held; `--apply` requires both
`--expected-catalog-sha256` and `--expected-titles-sha256`, re-verified
immediately before the staged atomic replacement; no automatic retry,
cleanup or rollback after the mutation starts.
