# Design: YT star-to-library via `direct/` subtree

**Date:** 2026-12-30
**Status:** approved by user (C-refined semantics), pending plan reviewer cycle
**Loop record:** inline compass loop in session 2026-12-30 (no scratch doc;
ledger carried here at exit per rule 6)

## Decision ledger (final state)

| # | Decision | Status |
|---|----------|--------|
| D1 | Semantics: **star or playlist-add on a YT song = pin** to `<yt-dir>/direct/`; stream-triggered downloads stay cache (reapable) | taken (user picked C-refined over A "everything" and B "star=pin" — C-refined IS B's mechanism with the explicit flag from source) |
| D2 | Implementation locus: octo-fiesta patch only (IsCacheDownload + base-path resolution); no fugue changes, no new endpoints | taken |
| D3 | navidrome mounts `direct/` read-only; songs become native library items | taken |
| D4 | Reaper (cleanup.py) skips `direct/` subtree | taken |
| D5 | `direct/` keeps fiesta's existing `<Artist>/<Album>/` file layout | taken (proposal accepted, user: "same file, just a new mounting point") |
| [superseded] | D1′ original user idea: yturl-searched songs go to `direct/` at download time | superseded by D1 (fiesta can't mark yturl-flow at download time; the search→download is decoupled — ForcePermanent is the real signal) |
| [superseded] | D1″ copier alternative: external script copies from streamed/yt into navidrome library | superseded by D2 (user: "seems stupid" to add a second mover; patch rides the automation we already run) |

## Problem

Songs fetched via yturl-search play through fugue but exist only as fiesta
catalog entries: ink-music can't playlist them (add no-ops), no client sees
them as library items. Root fix: explicitly-fetched YT songs become
navidrome library tracks.

## Mechanism (verified in octo-fiesta source, ~/Documents/Codes/personal/octo-fiesta)

- Every download carries `DownloadRequest` with `ForcePermanent`
  (`BaseDownloadService.cs:591-593`).
- `IsCacheDownload(request.ForcePermanent)` → `toCache` picks `CachePath`
  vs `DownloadPath` (`BaseDownloadService.cs:683`, `L1038`).
- Star (`SubSonicController.cs:1674-1769`) and playlist-add (`:2340-2360`)
  call `DownloadSongToPermanentAsync` / `PermanentizeCachedSongAsync` →
  `ForcePermanent: true`. Stream-triggered downloads pass `false`.
- `StarMode: DownloadAndFavorite` is already set on the yt service
  (compose), so the star flow is active.
- `StorageMode: Permanent` currently forces `toCache=false` for ALL
  downloads — the patch must override that so the star/stream distinction
  survives.

## Final semantics

1. `ForcePermanent == true` + provider YouTubeMusic → file under
   `<yt-dir>/direct/<Artist>/<Album>/01 - Title.m4a`
2. `ForcePermanent == false` → cache path (cleanup-reapable)
3. Non-YouTubeMusic providers unchanged (deezer keeps current behavior)
4. navidrome mounts `direct/` read-only → native library items in every
   client; same inode, no re-download (pin IS the download)
5. cleanup reaper never touches `direct/`

## Consequences accepted

- With the patch, `StorageMode: Permanent` no longer means "everything
  permanent" for yt: un-starred downloads become reapable cache. This is
  the intended semantics (restores cleanup.py's design).
- Existing `Unknown/` dir and `(1)`-suffixed dupes live in the cache dir —
  unaffected; `direct/` starts clean.
- Playlist-add on a not-yet-downloaded song downloads AND pins in one
  action (existing `DownloadSongToPermanentAsync` flow).
