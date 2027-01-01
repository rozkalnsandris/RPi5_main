#!/usr/bin/env bash
# Ausmalwiese: sync NEW UI (preview/ production build from coloring-pages main)
# to Cloudflare Pages project "ausmalwiese" when content or code changed.
# Triggers: publisher final step / file watcher / cron (2 min). No-op when
# catalog SHA + repo HEAD unchanged. Cutover 2026-12-30 (old container-based
# script kept as sync-to-pages.sh.bak-cutover-20261230).
# Canonical record: RPi5_main repo, ops/ausmalwiese-pages-sync/ - if you
# edit one copy, update the other.
set -uo pipefail
BASE="$HOME/muse-work/ausmalwiese-pages-pilot"
STATE="$BASE/.sync-state"
LOG="$BASE/sync.log"
SRV=/srv/coloring-pages-content/public
REPO="$HOME/muse-work/coloring-pages-sync"
WRANGLER="$BASE/node_modules/.bin/wrangler"
AUTH_HEADER_NAME="Authorization"
export TILE_WATERMARK_PYTHON="$HOME/.venvs/ausmalwiese-build/bin/python"
export TILE_WATERMARK_CACHE_DIR="$BASE/watermark-cache"
mkdir -p "$TILE_WATERMARK_CACHE_DIR"
log(){ echo "[$(date -Is)] $*" >> "$LOG"; }

FAILCOUNT="$BASE/.fail-count"
ALERTED="$BASE/.alerted"
CACHE_CLEAN_STAMP="$BASE/.cache-clean-stamp"
# Runs only via the EXIT trap set after the lock is taken (pre-lock exits are
# never counted). On failure: bump the consecutive-failure counter; at 3 in a
# row write $BASE/ALERT once (no user-readable Telegram sender exists on this
# host - the token lives in root-only /etc configs - so the alert channel is
# this file, picked up from the Muse side). On success: reset the counter
# and clear a raised alert.
finish(){
  local rc=${1:-$?}
  if [[ $rc -ne 0 ]]; then
    local n=0
    [[ -f "$FAILCOUNT" ]] && n=$(cat "$FAILCOUNT" 2>/dev/null || echo 0)
    [[ "$n" =~ ^[0-9]+$ ]] || n=0
    n=$((n+1)); echo "$n" > "$FAILCOUNT" || true
    log "run failed (exit $rc) - consecutive failures: $n"
    if (( n >= 3 )) && [[ ! -f "$ALERTED" ]]; then
      { echo "[$(date -Is)] Ausmalwiese sync: $n consecutive failed runs"
        echo "--- last 20 log lines ---"
        tail -20 "$LOG" 2>/dev/null
      } > "$BASE/ALERT" || true
      touch "$ALERTED" || true
      log "ALERT raised after $n consecutive failures - see $BASE/ALERT"
    fi
  else
    rm -f "$FAILCOUNT"
    if [[ -f "$ALERTED" ]]; then
      rm -f "$ALERTED" "$BASE/ALERT"
      log "sync recovered - alert cleared"
    fi
  fi
}
exec 9>"$BASE/.sync.lock"
if ! flock -n 9; then exit 0; fi
trap 'finish $?' EXIT
# Weekly watermark-cache tidy: drop entries untouched for >120 days. Never fatal.
if [[ ! -f "$CACHE_CLEAN_STAMP" ]] || [[ -n $(find "$CACHE_CLEAN_STAMP" -mtime +7 2>/dev/null) ]]; then
  find "$TILE_WATERMARK_CACHE_DIR" -type f -atime +120 -delete 2>/dev/null || true
  touch "$CACHE_CLEAN_STAMP" || true
fi
if [[ $(wc -l < "$LOG") -gt 2000 ]]; then tail -n 1000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
for _ in $(seq 1 24); do
  now=$(date +%s); mtime=$(stat -c%Y "$SRV/catalog.json" 2>/dev/null || echo 0)
  if (( now - mtime >= 12 )); then break; fi
  sleep 5
done
if (( now - mtime < 12 )); then log "catalog still settling after 120s - skipping this round"; exit 0; fi
CAT_SHA=$(sha256sum "$SRV/catalog.json" | cut -d" " -f1)
git -C "$REPO" fetch --quiet origin main 2>/dev/null || true
HEAD_SHA=$(git -C "$REPO" rev-parse origin/main 2>/dev/null || echo unknown)
COMBINED=$(printf "%s:%s" "$CAT_SHA" "$HEAD_SHA" | sha256sum | cut -d" " -f1)
if [[ -f "$STATE" ]] && [[ "$(cat "$STATE")" == "$COMBINED" ]]; then exit 0; fi
log "change detected (catalog ${CAT_SHA:0:8} head ${HEAD_SHA:0:8}) - rebuilding NEW UI payload"
STAGE=$(mktemp -d "$BASE/.stage.XXXXXX")
trap 'rc=$?; rm -rf "$STAGE"; finish $rc' EXIT
if ! (cd "$REPO" && git checkout main --quiet && git reset --hard --quiet origin/main) >>"$LOG" 2>&1; then log "ERROR: git update to origin/main failed"; exit 1; fi
if ! (cd "$REPO" && node tools/generate-english-titles.mjs --catalog "$SRV/catalog.json" --write) >>"$LOG" 2>&1; then log "ERROR: english titles generation failed"; exit 1; fi
HEAD_SHA=$(git -C "$REPO" rev-parse HEAD)
COMBINED=$(printf "%s:%s" "$CAT_SHA" "$HEAD_SHA" | sha256sum | cut -d" " -f1)
if ! (cd "$REPO" && node preview/build.ts --content "$SRV" --out "$STAGE/out" --production --with-media) >>"$LOG" 2>&1; then log "ERROR: preview build failed"; exit 1; fi
if ! (cd "$REPO" && node preview/tests/verify-build.ts "$STAGE/out" "$SRV" --production) >>"$LOG" 2>&1; then log "ERROR: verify-build failed"; exit 1; fi
for f in catalog.json topics.json categories.json category-topics.json; do
  [[ -f "$SRV/$f" ]] && cp "$SRV/$f" "$STAGE/out/$f"
done
# Credentials live outside git in an untracked 0600 env file (the
# rpi5-backup /etc-conf pattern): it provides the Cloudflare API token
# and account id that wrangler and the purge call below consume.
ENV_FILE="$HOME/.config/cloudflare/ausmalwiese-pages.env"
[[ -r "$ENV_FILE" ]] || { log "ERROR: credential env file missing: $ENV_FILE"; exit 1; }
# shellcheck disable=SC1090
source "$ENV_FILE"
export CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID
if (cd "$STAGE/out" && "$WRANGLER" pages deploy . --project-name=ausmalwiese --branch=main --commit-dirty=true) >>"$LOG" 2>&1; then
  PUB_SHA=$(curl -s -A "Mozilla/5.0" https://ausmalwiese.de/catalog.json | sha256sum | cut -d" " -f1)
  if [[ "$PUB_SHA" == "$CAT_SHA" ]]; then log "deploy OK - public catalog verified ${CAT_SHA:0:8}"; else log "ERROR: deploy done but public catalog SHA differs: ${PUB_SHA:0:8} (expected ${CAT_SHA:0:8}) - state NOT saved, will retry next run"; exit 1; fi
  ZONE_ID=$(cat "$HOME/.config/cloudflare/ausmalwiese-pages.zone" 2>/dev/null || true)
  PURGED=0
  if [[ -n "$ZONE_ID" ]]; then
    if curl -s -X POST "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/purge_cache" -H "${AUTH_HEADER_NAME}: Bearer ${CLOUDFLARE_API_TOKEN}" -H "Content-Type: application/json" -d "{\"hosts\":[\"ausmalwiese.de\",\"www.ausmalwiese.de\"]}" | grep -q "\"success\":true"; then
      log "cache purge OK"; PURGED=1
    else
      log "ERROR: cache purge FAILED"
    fi
  else
    log "ERROR: zone id missing - cannot purge"
  fi
  if [[ "$PURGED" -eq 1 ]]; then echo "$COMBINED" > "$STATE"; else log "state NOT saved - purge will be retried next run"; exit 1; fi
else
  log "ERROR: wrangler deploy FAILED"
  exit 1
fi
