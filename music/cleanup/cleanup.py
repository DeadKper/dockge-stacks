#!/usr/bin/env python3
"""Music library reaper: enforce ephemerality on streamed/ downloads.

Contract (spec 2026-12-18-music-jam): tracks land on disk via octo-fiesta
(STORAGE_MODE=Permanent); cleanup deletes streamed/ files that are neither
favorited nor in any playlist once older than GRACE_HOURS. Imported/ and
navidrome-data/ are never touched.
"""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

STREAMED_ROOT = Path("/srv/music/streamed")
MUSIC_ROOT = Path("/srv/music")
NAVIDROME_URL = os.environ.get("NAVIDROME_URL", "http://navidrome:4533")
ADMIN_USER = os.environ.get("ADMIN_USER", "")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
GRACE_HOURS = float(os.environ.get("GRACE_HOURS", "6"))
CLEANUP_ENABLED = os.environ.get("CLEANUP_ENABLED", "false").lower() == "true"
RUN_INTERVAL = int(os.environ.get("CLEANUP_DRY_RUN_INTERVAL", "3600"))


def subsonic_call(endpoint, params):
    """Subsonic REST call (token auth). Raises on HTTP or API error."""
    salt = str(int(time.time()))
    pwd = os.environ.get("ADMIN_PASSWORD", "")  # read fresh: subsonic wire protocol mandates md5(password+salt); noqa: S324
    token = hashlib.new("md5", (pwd + salt).encode()).hexdigest()  # noqa: S324
    q = dict(params)
    q.update({"u": ADMIN_USER, "t": token, "s": salt, "v": "1.16.1", "c": "music-cleanup", "f": "json"})
    parsed = urllib.parse.urlsplit(NAVIDROME_URL)
    if parsed.scheme not in {"http", "https"}:
        raise RuntimeError(f"NAVIDROME_URL must be http(s), got {parsed.scheme!r}")
    url = f"{NAVIDROME_URL}/rest/{endpoint}?{urllib.parse.urlencode(q)}"
    try:
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler())
        with opener.open(url, timeout=30) as r:  # noqa: S310 - scheme allowlisted above
            data = json.load(r)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"navidrome unreachable: {exc}") from exc
    if data.get("subsonic-response", {}).get("status") != "ok":
        raise RuntimeError(f"subsonic {endpoint} failed: {data}")
    return data["subsonic-response"]


def keep_set():
    """IDs that must survive: every favorite (starred) + every playlist entry."""
    keep = set()
    resp = subsonic_call("getStarred2", {})
    for song in resp.get("starred2", {}).get("song", []):
        keep.add(song["id"])
    resp = subsonic_call("getPlaylists", {})
    for pl in resp.get("playlists", {}).get("playlist", []):
        detail = subsonic_call("getPlaylist", {"id": pl["id"]})
        for entry in detail.get("playlist", {}).get("entry", []):
            keep.add(entry["id"])
    return keep


def id_to_path_map():
    """Map navidrome song id -> library-relative path (paged search3 walk)."""
    idmap = {}
    offset = 0
    while True:
        resp = subsonic_call("search3", {"query": "", "songCount": 500, "songOffset": offset})
        songs = resp.get("searchResult3", {}).get("song", [])
        if not songs:
            break
        for s in songs:
            idmap[s["id"]] = s.get("path", "")
        offset += len(songs)
        if len(songs) < 500:
            break
    return idmap


def trigger_start_scan():
    """Best-effort (never raises) navidrome startScan so removed files stop being advertised.
    Never raises: a failed scan must not fail the reaper run."""
    try:
        subsonic_call("startScan", {})
        print("startScan: ok", flush=True)
    except Exception as exc:  # noqa: BLE001 - scan is best-effort, reaper keeps running
        print(f"startScan failed: {exc}", file=sys.stderr, flush=True)


def reap(dry_run=True):
    """One cleanup pass. Returns candidate count (deleted if not dry)."""
    keep = keep_set()
    idmap = id_to_path_map()
    keep_paths = {idmap[i] for i in keep if i in idmap}
    now = time.time()
    deleted = 0
    for f in sorted(STREAMED_ROOT.rglob("*")):
        if not f.is_file() or f.suffix in {".json", ".lrc"}:
            continue
        rel = str(f.relative_to(MUSIC_ROOT)) if MUSIC_ROOT in f.parents else str(f)
        if rel in keep_paths or any(rel.endswith(p) or p.endswith(rel) for p in keep_paths):
            continue
        if now - f.stat().st_mtime < GRACE_HOURS * 3600:
            continue
        deleted += 1
        print(f"{'DRY ' if dry_run else 'DEL'} {rel}")
        if not dry_run:
            f.unlink()
    for d in sorted(STREAMED_ROOT.rglob("*"), reverse=True):
        if d.is_dir() and not any(d.iterdir()) and not dry_run:
            d.rmdir()
    if deleted > 0 and not dry_run:
        trigger_start_scan()
    return deleted


def main():
    print(f"cleanup: enabled={CLEANUP_ENABLED} grace={GRACE_HOURS}h interval={RUN_INTERVAL}s")
    if not ADMIN_USER or not ADMIN_PASSWORD:
        sys.exit("ADMIN_USER/ADMIN_PASSWORD required")
    while True:
        try:
            n = reap(dry_run=not CLEANUP_ENABLED)
            print(f"pass: {n} candidate(s), enabled={CLEANUP_ENABLED}", flush=True)
        except Exception as exc:  # noqa: BLE001 - sidecar must survive transient navidrome errors
            print(f"pass error: {exc}", file=sys.stderr, flush=True)
        time.sleep(RUN_INTERVAL)


if __name__ == "__main__":
    main()
