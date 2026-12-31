# Ausmalwiese Pages sync — kanoniskais pieraksts

Šī mape ir **kanoniskā kopija** Ausmalwiese deploy ķēdes skriptiem.
Runtime kopijas dzīvo uz RPi5: `~/muse-work/ausmalwiese-pages-pilot/`
(`sync-to-pages.sh`, `watch-trigger.py`). **Labojot vienu kopiju, labo arī otru.**

## Kā ķēde strādā

- `sync-to-pages.sh` būvē jauno UI no `coloring-pages` main + `/srv/coloring-pages-content/public`
  un deployo uz Cloudflare Pages projektu `ausmalwiese`, ja mainījies katalogs vai kods.
- Sync lieto **atsevišķu klonu** `~/muse-work/coloring-pages-sync` (nevis kopīgo `coloring-pages` klonu).
- Trigeri: cron (lietotājs andris) ik 2 min:
  `*/2 * * * * /home/andris/muse-work/ausmalwiese-pages-pilot/sync-to-pages.sh`
  plus systemd user units `ausmalwiese-pages-trigger.service`, kas palaiž `watch-trigger.py`
  (tas vēro catalog/sitemap/trigger failus un iedarbina sync dažas sekundes pēc publicēšanas; cron ir drošības tīkls).
- Purge pēc deploya notiek pēc hostname (`ausmalwiese.de`, `www.ausmalwiese.de`), nevis purge_everything.
- Watermark preview keša: `~/muse-work/ausmalwiese-pages-pilot/watermark-cache`
  (skripts reizi nedēļā iztīra ierakstus, kas nav aiztikti >120 dienas).

## Noslēpumi

Skriptos noslēpumu vērtību **nav**: Cloudflare tokens/konts/zona tiek lasīti runtime brīdī
no `~/.config/cloudflare/` failiem (tiesības 600).

## Kļūdu brīdinājums

Pēc 3 neveiksmīgiem runiem pēc kārtas skripts raksta `ALERT` failu pilot direktorijā
(`.fail-count` / `.alerted` stāvoklis blakus). Uz hosta lietotājam lasāma Telegram sendera nav —
backup paziņojumu tokens glabājas root-only `/etc/rpi5-backup.conf` un `/etc/rpi-update.conf` —
tāpēc brīdinājuma kanāls ir ALERT fails, ko paņem no Muse puses.
