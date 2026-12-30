# Plan: YT star-to-library via `direct/` subtree

**Date:** 2026-12-30
**Status:** approved (C-refined: star/playlist-add pins to `direct/`)
**Scope:** octo-fiesta patch (1 file + tests), cleanup.py (1 path check), compose (1 mount), deploy, verify
**Non-goals:** no fugue changes, no new endpoints, no enumeration work (separate open issue)

## Problem

Songs fetched by yturl-search play fine through fugue, but they only exist as
fiesta catalog entries — ink-music can't playlist them (add no-ops) and no
client sees them as library items. Root fix: put explicitly-fetched YT songs
into navidrome's music folder so they become first-class library tracks.

## Mechanism (verified in octo-fiesta source)

- Every download carries `DownloadRequest` with `ForcePermanent`
  (`BaseDownloadService.cs:591-593`).
- `IsCacheDownload(request.ForcePermanent)` → `toCache` picks
  `CachePath` vs `DownloadPath` (`BaseDownloadService.cs:683, L1038`).
- Star (`SubSonicController.cs:1674-1769`) and playlist-add (`:2340-2360`)
  already call `DownloadSongToPermanentAsync` / `PermanentizeCachedSongAsync`
  → `ForcePermanent: true`. Plain stream-triggered downloads pass `false`.
- `StarMode: DownloadAndFavorite` is already set on the yt service.
- `StorageMode: Permanent` currently forces `toCache=false` for *all*
  downloads — the patch must override that so the star/stream distinction
  survives.

## Decision semantics

- **Star or add-to-playlist on a YT song = pin** → file lands in
  `<yt-dir>/direct/<Artist>/<Album>/01 - Title.m4a`
- Un-starred, stream-triggered downloads = cache → normal download path
  (reapable by cleanup as today)
- navidrome mounts `<yt-dir>/direct` read-only → pinned songs are native
  library items in every client
- Same inode, no double download (the pin *is* the download)

## Steps

### Phase 1 — octo-fiesta patch (`replaygain` patch file gains a hunk or new `yt-direct.patch`)

1. **RED test** in `octo-fiesta.Tests`: `DownloadSongCoreAsync` with
   `ForcePermanent: true` on YouTubeMusic provider resolves target path
   under `<DownloadPath>/direct/…`; with `ForcePermanent: false` → normal
   path; non-YouTubeMusic provider + `ForcePermanent: true` → unchanged
   (deezer keeps its own behavior).
2. **GREEN** in `BaseDownloadService.cs`:
   - `IsCacheDownload`: return `true` unless `request.ForcePermanent`
     (restore cache semantics for stream-triggered downloads even under
     `StorageMode: Permanent`)
   - Permanent-path resolution for YouTubeMusic provider:
     prefix `direct/` after the download root.
3. Suite green; build via the automation repo.

### Phase 2 — compose + reaper

1. navidrome service gains volume
   `/srv/music/streamed/yt/direct:/music/streamed/yt:ro`
   (appears under the existing `/music` root scan).
2. cleanup.py: reaper walk skips any path containing `/direct/` (explicit
   guard + test in the repo's self-check).
3. Create `/srv/music/streamed/yt/direct` on VPS before deploy (bind-mount
   inode gotcha: mount target must exist before container start).

### Phase 3 — deploy + verify

1. Push patch to `octo-fiesta-image`, trigger workflow, pin new digest in
   compose (stacks repo, commit → push → VPS fetch+reset → compose up).
2. Probe sequence (token auth through fugue):
   - star the roki song (`/rest/star?id=…`) → file appears under
     `/srv/music/streamed/yt/direct/Mori Calliope/…`
   - navidrome rescan (schedule or manual trigger) → song appears in
     navidrome library with its own native id
   - `/rest/getAlbumList2` or search on navidrome path finds it
   - un-starred stream-triggered download lands in the cache dir and is
     reapable
3. Trigger navidrome scan after first pins; verify in ink-music: pinned
   song visible in library, playlist-add persists.

### Rollback

- Swap compose image pin back to previous digest; navidrome extra mount is
  inert (empty dir); cleanup reaper skip is harmless without the patch.

## Verification gates

- Patch: full octo-fiesta test suite green before publish (automation gate).
- Fugue regression: token search "roki" still 3/3 fanout after deploy.
- E2E: star → file in `direct/` → navidrome library → ink-music playlist.

## Open items parked (not this plan)

- Empty-library enumeration for ink-music browse (empty-query search3
  idiom) — separate design.
- `(1)`-suffixed dupes + `Unknown/` in the streamed cache dir — cleanup
  scope, unchanged.
