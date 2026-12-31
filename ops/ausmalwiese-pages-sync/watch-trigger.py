#!/usr/bin/env python3
"""Fire sync-to-pages.sh shortly after a publish lands on disk.
Watches catalog.json + sitemap.xml (sitemap is the last publish write).
Polls mtimes every 2 s; on change waits for 8 s of quiet, then runs the
sync script (which re-checks content hashes, so a pure touch is a no-op).
The 2-minute cron stays as a safety net for image-only changes."""
import subprocess, time
from pathlib import Path

BASE = Path.home() / "muse-work" / "ausmalwiese-pages-pilot"
FILES = [Path("/srv/coloring-pages-content/public/catalog.json"),
         Path("/srv/coloring-pages-content/public/sitemap.xml"),
         Path("/srv/coloring-pages-content/state/pages-sync.trigger")]
LOG = BASE / "trigger.log"
SYNC = BASE / "sync-to-pages.sh"

def mtimes():
    out = []
    for f in FILES:
        try: out.append(f.stat().st_mtime_ns)
        except FileNotFoundError: out.append(None)
    return tuple(out)

def log(msg):
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with LOG.open("a") as fh: fh.write(f"[{ts}] {msg}\n")

def main():
    base = mtimes()
    log(f"watcher started, baseline={base}")
    while True:
        time.sleep(2)
        cur = mtimes()
        if cur == base: continue
        # change seen: wait for 8 s of quiet (publish writes take ~5 s)
        quiet_since = time.time(); last = cur; deadline = time.time() + 180
        while time.time() < deadline:
            time.sleep(1)
            now = mtimes()
            if now != last: last = now; quiet_since = time.time()
            if time.time() - quiet_since >= 8: break
        log("publish change settled - running sync")
        r = subprocess.run([str(SYNC)], capture_output=True, text=True)
        log(f"sync exit={r.returncode}")
        base = mtimes()

if __name__ == "__main__":
    main()
