# Coloring Pages catalogue translations (English) v1

## Purpose

The sitemap generator emits an English detail URL
(`https://ausmalwiese.de/en/detail.html?id=...`) only for catalogue records
that carry a published English translation: `translations.en.title` must be a
nonempty string. The ADMIN catalogue (`/srv/coloring-pages-content/public/
catalog.json`) is produced by the importer/admin flow and carries no
`translations` field, so without this merge step no English detail URLs can
ever appear in the sitemap, even though the generator and the sitemap
publisher are already English-aware.

`coloring-pages-catalog-translations` is the one-shot merger that closes
this gap: it writes the reviewed English titles into the catalogue as
`translations.en.title`, in the ADMIN's own serialization
(`json.dumps(records, ensure_ascii=False, indent=2)` + final LF), so the
merged key round-trips through later ADMIN operations unchanged.

## Files

| Role | Source (this repo) | Installed |
| --- | --- | --- |
| Merger | `ops/bin/coloring-pages-catalog-translations` | `/usr/local/bin/coloring-pages-catalog-translations` (root:root 0755) |
| Titles data | `ops/vendor/coloring-pages-english-titles.json` | `/usr/local/share/coloring-pages/english-titles.json` (root:root 0444) |
| Installer | `scripts/install-coloring-pages-catalog-translations-v1.py` | — (run from the verified checkout) |

The installer is first-install-only: it verifies the `~/RPi5_main` checkout
is clean, on branch `main`, at the exact `--expected-rpi5-main-sha`, and
fails closed if either install target already exists.

## Data source and refresh flow

The canonical English titles live in the coloring-pages repository:
`js/english-titles.js` (`globalThis.AusmalEnglishTitles`). The file holds two
entry forms, and both are catalogue titles: plain string entries and
object-valued worksheet/set entries (`{title, category}`), of which only
the `title` is merged (the `category` is a site-side guard, not catalogue
data). Together they cover the whole catalogue (658 entries: 628 numeric
7-digit IDs, 22 slugs, 8 `cp-` IDs). The vendored JSON is the flat
`{id: title}` map extracted from both forms, serialized with
`json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)` + LF.

Refresh flow when titles change:

Since the publishing simplification (2027-01-01), the ADMIN publisher
writes each new page's English title into the catalogue record at import
time (`translations.en.title`), and the site build derives
`js/english-titles.js` from the catalogue. This merger is therefore a
**repair tool only**: it is no longer part of the daily publish path, and
the vendored map is a frozen snapshot of the titles as of 2027-01-01.
The unit test no longer pins exact entry counts; it checks the snapshot
stays well-formed and internally consistent.

To repair a catalogue whose records lost their English titles:

1. Regenerate `ops/vendor/coloring-pages-english-titles.json` from the
   catalogue itself (every record's `translations.en.title`) and land
   that in RPi5_main by PR.
2. Refresh the installed data file from the merged RPi5_main checkout
   (the installer is first-install-only, so a data refresh replaces the
   root-owned 0444 file through a separately reviewed step — never by
   editing it in place ad hoc).
3. Run the merger (`--check`, then SHA-bound `--apply`).
4. Republish the sitemap with the sitemap publisher so the English
   detail URLs are picked up.

## Merger semantics

For each catalogue record, in catalogue order:

- ID present in the titles map: `translations.en` is set to
  `{"title": <title>}`. `translations` is appended as the record's last key
  when newly created and keeps its position when it already exists; other
  language keys under `translations` are preserved.
- ID absent from the titles map: an existing `translations.en` is removed;
  if `translations` becomes empty it is removed entirely.
- All other record keys, values and order are untouched. A run that changes
  nothing is byte-identical to the input catalogue.

## Guards

- Runs only as user `andris`, never root.
- Takes the shared Drive-ingest lock
  (`/srv/coloring-pages-content/state/drive-ingest/.lock`) with
  `flock(LOCK_EX|LOCK_NB)` for the whole run and fails closed while it is
  held; the replacement-reservation guard embedded in the repo's
  standalone writers applies as usual.
- `--apply` requires both `--expected-catalog-sha256` and
  `--expected-titles-sha256`; both snapshots are re-verified immediately
  before the staged replacement, and any drift stops the run with the
  stage file left in place for manual review (no retry, cleanup or
  rollback).
- Fail-closed validation: the titles map must be a flat string→string
  object with valid IDs (pattern `^[a-z0-9]+(?:-[a-z0-9]+)*$`, ≤ 48 chars)
  and clean titles (nonempty, unpadded, ≤ 200 chars, no control
  characters); titles IDs that no longer exist in the catalogue (archived
  or permanently deleted pages) are skipped and reported in the result as
  `unknown_titles_skipped` — they never block the merge; catalogue IDs
  must be unique; an existing `translations` must be an object and its
  `en` an object. Any violation stops the run before any write.
- The catalogue is replaced atomically (`os.replace` of the fsynced stage
  file `.catalog.json.translations.partial`, final mode 0644) and the
  published bytes are re-read and verified.

Output is a single line `COLORING_CATALOG_TRANSLATIONS ` + JSON with the
before/after catalogue SHA-256, the titles SHA-256, record and
English-title counts, added/updated/removed counts, and
`mutation_started`. `--check` reports `CHECK_PASS` (or `NO_CHANGE` when the
catalogue is already merged); a no-change `--apply` reports `APPLY_PASS`
with `mutation_started: false`.

## Operational notes

- Records created by the publisher carry their English title from import
  time; the merger stays idempotent, so running it as a repair is safe
  and only adds/updates/removes the English titles that actually
  changed. Beware: because the merge removes `translations.en` from
  records absent from the titles map, a repair run must use a snapshot
  regenerated from the current catalogue (see the refresh flow above),
  never the frozen 2027-01-01 snapshot against a newer catalogue.
- The merger never edits the installed titles file and never touches the
  sitemap; sitemap publication stays a separate step through the sitemap
  publisher.
