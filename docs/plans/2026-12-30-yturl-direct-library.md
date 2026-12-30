# Plan: YT star-to-library via `direct/` subtree

**Design doc:** `docs/plans/2026-12-30-yturl-direct-library-design.md` (copy of the compass-exit doc)
(rules and decision semantics live there; this plan links, not copies)
**Status:** sign-off (reviewer run 010b604a: OK with notes; both notes fixed in same pass — repo-local design copy + regression probe restored). Awaiting user implementation approval.
**Scope:** octo-fiesta patch (1 file + tests), cleanup.py (1 path check + test), compose (1 mount), deploy, verify
**Non-goals:** no fugue changes, no new endpoints, no enumeration work (separate open issue)

**Prereqs & assumptions:**

- Star flow sets `ForcePermanent: true` on downloads | `SubSonicController.cs:1674-1769` + `:2340-2360` show `DownloadSongToPermanentAsync` / `PermanentizeCachedSongAsync` on star and playlist-add (2026-12-30 source read) | validated
- `IsCacheDownload` + `toCache` base-path split exists and is patchable | `BaseDownloadService.cs:683, :713, :1038` (2026-12-30 source read; 713 is the `IsCacheDownload` body the patch changes) | validated
- `StarMode: DownloadAndFavorite` active on yt service | compose env `Subsonic__StarMode: DownloadAndFavorite` (2026-12-30) | validated
- fiesta skips re-download when the target file already exists | user assertion (m10978: "file cannot be downloaded 2 times since already exists"); NOT verified in source | deferred (verify in Task 1 by reading `DownloadSongCoreAsync`/`SaveDownloadStreamToFileAsync` overwrite logic; if false, add exists-check to the patch)
- navidrome rescans automatically (periodic) without manual trigger | navidrome `ScanSchedule` config; deployed instance has default schedule | deferred (verify schedule on VPS during Task 3; manual rescan fallback exists in UI)
- `direct/` bind-mount target created before container start | bind-mount inode gotcha (wiki `music/token-auth-fanout-v025.md`) | missing → Task 2 step creates the dir BEFORE `docker compose up`; hard-blocks deploy if skipped
- ink-music reads navidrome-native items normally (playlist/star work on navidrome-backed songs) | user confirmed ink-music as main client; navidrome-native paths are standard Subsonic | deferred (final verification gate is ink-music end-to-end anyway)

## Steps

### Task 1 — octo-fiesta patch (new `yt-direct.patch` in `octo-fiesta-image`; rollback-isolated from `replaygain.patch`; add one README patch-list line)

1. **RED test** in `octo-fiesta.Tests`: `DownloadSongCoreAsync` with
   `ForcePermanent: true` on YouTubeMusic provider resolves target path
   under `<DownloadPath>/direct/…`; `ForcePermanent: false` → normal
   path; non-YouTubeMusic provider + `ForcePermanent: true` → unchanged.
   Construct `YouTubeMusic__DownloadPath` explicitly in test settings
   (pattern: `BaseDownloadServiceProviderPathOverrideTests.cs`).
2. **GREEN** in `BaseDownloadService.cs`:
   - `IsCacheDownload`: return `true` unless `request.ForcePermanent`
     (restores cache semantics for stream-triggered downloads under
     `StorageMode: Permanent`)
   - Permanent-path resolution for YouTubeMusic: prefix `direct/` after
     the download root
3. While in source: verify the exists-check assumption (prereq 4); add a
   skip-if-exists guard if absent.
4. Full suite green (`dotnet test`); build via automation repo.

### Task 2 — compose + reaper

1. navidrome service gains volume
   `/srv/music/streamed/yt/direct:/music/yt-direct:ro` (as library subdir of
   the ro `/music` bind — the original target path can't be mkdir'd inside it).
2. cleanup.py: reaper walk skips any path containing `/direct/` — RED test
   in the repo's self-check first, then the guard.
3. Create `/srv/music/streamed/yt/direct` on VPS BEFORE `docker compose up`
   (prereq 6: bind-mount inode gotcha).

### Task 3 — deploy + verify

1. Push patch to `octo-fiesta-image`, trigger workflow, pin new digest in
   compose (stacks main → push → VPS fetch+reset → compose up).
2. Probe sequence (token auth through fugue):
   - star the roki song (`/rest/star?id=…`) → file appears under
     `/srv/music/streamed/yt/direct/Mori Calliope/…`
   - navidrome scan (manual trigger if schedule deferred) → song appears
     with native id
   - search on navidrome path finds it
   - un-starred stream-triggered download lands in cache dir, reapable
   - fugue regression: token search "roki" still fans out 3/3 (shared
     image touched both fiestas)
4. User confirmation from ink-music: pinned song in library, playlist-add
   persists. (Never claim fixed without this — standing rule.)

## Rollback

Swap compose image pin back to previous digest; navidrome extra mount is
inert on an empty dir; reaper skip is harmless without the patch.
