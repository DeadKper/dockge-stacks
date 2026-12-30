# Navidrome Catalog Overlay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make navidrome the sole catalog/RG/playback source for fiesta-downloaded music, with fiesta as downloader-only.

**Architecture:** Remove the yt-direct special case (patch, mount, dir). Mount `streamed/{deezer,yt}` into navidrome. Fugue gains per-backend knobs (`navidrome_instance`, dedicated admin creds): after a proxied download completes, fire debounced navidrome `startScan`; playback prefers a navidrome twin (existing dedup fingerprint machinery) over the fiesta source; `getSong` responses merge the nav twin's `replayGain`.

**Tech Stack:** Rust (fugue fork, src/proxy + src/dedup + src/cache), C# (octo-fiesta patch removal via octo-fiesta-image patch list), Docker Compose (mounts), Python (cleanup.py reaper + tests).

**Spec:** `/tmp/pi/8fac1a39d299384be2e414be2c7ecd58/specs/2026-12-30-navidrome-catalog-overlay-design.md` (ledger D1–D6, flow, consequences, review trail)

## Global Constraints

- Fiesta is downloader-only: fugue never serves client streams from a fiesta backend for nav-known songs (D6).
- Navidrome never affects search positioning: no weight/boost/search-result changes (D4).
- Scan trigger uses dedicated admin creds only, never the backend's own user (D3).
- `StreamWhileDownloading` stays false (verified default, SubsonicSettings.cs:285).
- Navidrome mounts are read-only (`:ro`).
- Never echo credentials; extract from `/opt/stacks/music/.env` in-process only.
- Test-first (RED) for every behavior change; full suite before commit, never just the touched test.
- octo-fiesta test run: `docker run --rm -v $PWD:/src -w /src mcr.microsoft.com/dotnet/sdk:10.0 dotnet test octo-fiesta.Tests -c Release` (~7 s); suite must show `Failed: 0`.
- Compose deploys on VPS `ssh root@homelab`, stack dir `/opt/stacks/music`.

## Review Focus

1. **First-play latency**: a fresh song's first play must complete download+scan+match within ~6 s total; a reasonable person expects playback to start, not a spinner that never resolves. Pinned by Task 6 Step 3's live probe.
2. **Match false-positives**: two distinct songs with same title/artist (covers, rerecorded versions — e.g. the two Brenda Lee "Rockin' Around The Christmas Tree" entries) must not cross-match; expected behavior: separate items, no wrong-audio. Pinned by Task 5's fingerprint-collision test.
3. **Reaper vs keep-set coupling**: with the `direct/` skip removed but `streamed/yt` unmounted, favorited yt files must still survive (idmap sees them via the D2 mount landing first). Pinned by Task 3's ordering + Task 4's test.
4. **Scan on delete**: a reaper-deleted file's navidrome item must disappear at the next scan; a reasonable person expects no ghost items. Pinned by Task 4's cleanup.py scan step + Task 6 Step 6's verification.
5. **Scan storm**: a burst of downloads (album download triggers many files) must not fire N startScans; expected: debounced to ~one per few seconds. Pinned by Task 5 Step 3's debounce test.
6. **Twin visibility delay**: a just-scanned song's nav twin must be resolvable without waiting for the periodic refresh tick (default 300 s); expected: overlay active from the second play. Pinned by Task 5 Step 4's post-scan refresh test.

---

### Task 1: Pre-execution probes (VPS)

**Files:** none (verification only)

**Interfaces:**
- Consumes: nothing
- Produces: confirmed startScan behavior + current navidrome mount list; grounds Tasks 3, 5

- [ ] **Step 1: Probe navidrome startScan with admin creds**

On VPS, extract admin creds from `/opt/stacks/music/.env` in-process (python regex, never echo), call `POST /rest/startScan` on `127.0.0.1:4533`, then `getScanStatus`.
Expected: `status=ok`; scanCount/presence of scan activity.

- [ ] **Step 2: Record navidrome container mounts**

`docker inspect navidrome --format mounts` → expect exactly `/srv/music/library -> /music` and `/srv/music/streamed/yt/direct -> /music/yt-direct` today.

- [ ] **Step 3: Check navidrome default scan schedule**

Check whether navidrome auto-scans without explicit startScan (download a throwaway dz song, wait ≤2 min, query its presence via search3). If it self-scans, Task 5's trigger is a latency nicety, not a necessity — record the finding.

### Task 2: octo-fiesta — remove yt-direct patch

**Files:**
- Modify: `/home/missael/Documents/Codes/personal/octo-fiesta-image/yt-direct.patch` → delete file
- Modify: `/home/missael/Documents/Codes/personal/octo-fiesta-image/.github/workflows/build.yml` (remove `yt-direct.patch` from the `for p in` loop)
- Modify: `/home/missael/Documents/Codes/personal/octo-fiesta` branch `yt-direct`: delete `octo-fiesta/Services/Common/YtDirectStorage.cs`, `octo-fiesta.Tests/YtDirectStorageTests.cs` (test project root, not Services/Common), revert the 2 wiring hooks in `BaseDownloadService.cs` (L716 `IsCacheDownload` OR-term, L1040 `ResolvePermanentPath` → back to plain `basePath`). ReplayGainTagger stays untouched (D5).
- Test: `octo-fiesta.Tests` full suite

**Interfaces:**
- Produces: octo-fiesta branch without yt-direct (used by Task 3's image build via the image repo's patch list)

- [ ] **Step 1: Revert the wiring hooks in octo-fiesta repo** (L716: remove `|| YtDirectStorage.IsCacheDownload(ProviderName, forcePermanent)` OR-term; L1040: `basePath = toCache ? CachePath : DownloadPath`)

- [ ] **Step 2: Delete `YtDirectStorage.cs` + its test file**

- [ ] **Step 3: Run full test suite**

Run: `docker run --rm -v $PWD:/src -w /src mcr.microsoft.com/dotnet/sdk:10.0 dotnet test octo-fiesta.Tests -c Release`
Expected: `Failed: 0` (suite drops from 1146 by the 3 removed YtDirectStorage tests)

- [ ] **Step 4: Regenerate `yt-direct.patch`? No — delete it.** Remove the patch file from octo-fiesta-image repo and drop it from build.yml's loop.

- [ ] **Step 5: Trigger the image build** (workflow dispatch or push) and confirm: workflow green, patches apply, new digest printed. Record digest for Task 3.

- [ ] **Step 6: Commit both repos** (octo-fiesta branch merge to its main per repo convention; octo-fiesta-image commit "drop yt-direct patch").

### Task 3: compose — mounts + image pin (with reaper ordering, per review finding 2)

**Files:**
- Modify: `music/compose.yaml` (navidrome service mounts + fiesta image digest)
- Test: deploy + navidrome search probe on VPS

**Interfaces:**
- Consumes: Task 2's image digest
- Produces: navidrome sees `streamed/deezer` + `streamed/yt`; gates Task 4's reaper change (mounts MUST exist before the skip is removed)

- [ ] **Step 1: Edit compose.yaml navidrome service**: remove `/srv/music/streamed/yt/direct:/music/yt-direct:ro`; add `/srv/music/streamed/deezer:/music/deezer:ro` and `/srv/music/streamed/yt:/music/yt:ro`. Update the comment lines (navidrome block L16-18) and the fiesta comment block's patch list (L22-24: drop `+ yt-direct`).

- [ ] **Step 2: Pin the fiesta image digest** from Task 2 in both fiesta services.

- [ ] **Step 3: Deploy to VPS**: `ssh root@homelab` → `/opt/stacks/music` → `docker compose up -d`. Move `direct/` contents: `mv /srv/music/streamed/yt/direct/Mikito-P /srv/music/streamed/yt/` then `rmdir /srv/music/streamed/yt/direct` (design D1: no user data — starred song was unstarred 2026-12-30).

- [ ] **Step 4: Trigger navidrome scan** (startScan from Task 1's probe helper), then probe `search3 query=HELP` on navidrome directly (port 4533).
Expected: dz songs (Kobo HELP!!) appear as navidrome items; no `/music/yt-direct` mount in `docker inspect navidrome`.

- [ ] **Step 5: Commit dockge-stacks** ("navidrome: bare mounts of streamed backends, drop yt-direct").

### Task 4: reaper — drop direct/ skip + scan-on-delete

**Files:**
- Modify: `music/cleanup/cleanup.py` (remove L92-93 skip; add startScan call after deleting pass)
- Test: `tests/music/run_tests.py`

**Interfaces:**
- Consumes: Task 3's mounts (ordering constraint)
- Produces: reaper treats yt = dz; navidrome reflects deletions

- [ ] **Step 1: RED test — update `test_reap_skips_direct_subtree`** → rename/replace with `test_reap_reaps_nested_yt_files` asserting a nested `streamed/yt/<Artist>/<Album>/file` IS reaped when unkept and old (Rule semantics: no skip anymore).

- [ ] **Step 2: RED test — `test_reap_triggers_scan_after_delete`**: mock HTTP (existing test mock infra) asserting startScan is called once when ≥1 file deleted, and zero times when nothing deleted.

- [ ] **Step 3: Run both**, expect FAIL.

- [ ] **Step 4: Implement**: delete the L92-93 skip; add post-pass `startScan` using the script's existing creds/NAVIDROME_URL (only when `deleted > 0`).

- [ ] **Step 5: Full suite**, expect PASS.

- [ ] **Step 6: Commit** ("reaper: yt=dz semantics, scan after delete").

### Task 5: fugue — knobs, scan trigger, nav-overlay playback, getSong RG merge

**Files:**
- Modify: `/home/missael/Documents/Codes/personal/fugue/src/config.rs` (`BackendConfig`: add `navidrome_instance: Option<bool>`; admin creds come from env vars `NAVIDROME_ADMIN_USER`/`NAVIDROME_ADMIN_PASSWORD` read at config load; validation in the L400-445 loop: instance=true requires both env vars present)
- Modify: `fugue.toml` template/docs: document knobs
- Modify: `src/proxy/stream.rs` (`proxy_stream` completion hook) or `src/subsonic/media.rs` (download-triggering stream path): after a successful non-ranged (or full-completion) proxy through a `navidrome_instance` backend, fire debounced `startScan`
- Modify: `src/dedup/resolver.rs` or new small module: given a namespaced ext- id, look up its fingerprint's nav-member (backend marked navidrome_instance) → prefer that member as stream source (overlay: nav first, health-checked, else fall through to existing source order)
- Modify: `src/subsonic/browsing.rs` `get_song`: after `canon::apply`, if the routed backend is a navidrome_instance backend, look up the nav twin by fingerprint and merge its `replayGain` object into the response
- Test: fugue's test harness (cargo test)

**Interfaces:**
- Consumes: existing `track_fingerprint` (dedup/matcher.rs), `dedup_members`/`dedup_groups` tables, `resolve_best_sources`, `stream_with_fallback` (media.rs:41), `get_song` post-processing slot (browsing.rs:220-243), `BackendConfig` (config.rs:220-247)
- Produces: config knobs (Task 6's compose fugue.toml); overlay behavior (Task 6's verification)

- [ ] **Step 1: RED test — config validation**: backend with `navidrome_instance = true` and the `NAVIDROME_ADMIN_USER`/`NAVIDROME_ADMIN_PASSWORD` env vars unset fails config load with a clear message; instance absent (or false) defaults false and env vars not required; unknown fields still ignored (no deny_unknown_fields today).

- [ ] **Step 2: Implement** `navidrome_instance` knob on `BackendConfig` + env-var admin-cred read at startup + validation. Commit.

- [ ] **Step 3: RED test — debounce**: N scan requests within the window coalesce to 1 `startScan` call (mock HTTP); spaced calls each fire.

- [ ] **Step 4: Implement scan trigger**: in the stream/download completion path, if backend `navidrome_instance` (signal: `proxy_stream` completion in `proxy/stream.rs`), schedule debounced `startScan` via the env-var admin creds (token auth `u/t/s` md5, same scheme fugue already signs backend calls with). Then refresh the navidrome backend via `refresh_backend` (its catalog gains the file) followed by `run_dedup` (global; dedup/mod.rs:60), so the nav twin enters `dedup_members` immediately — the periodic `refresh_all` only re-runs `run_dedup` when `any_changed` and defaults to `refresh_interval_secs = 300`, which would otherwise delay the twin by up to 5 min (review F1). RED test: after the scan trigger, `resolve_best_sources` (or the fingerprint lookup) sees the nav member without waiting for the periodic tick.

- [ ] **Step 5: RED test — overlay preference**: given a dedup fingerprint with members on navidx and fiesta backend, `resolve` returns nav member first when nav healthy; falls through to fiesta when nav unavailable.

- [ ] **Step 6: RED test — collision fallback**: two songs with identical artist+title but different album/track number (the two Brenda Lee "Rockin' Around The Christmas Tree" entries) must NOT cross-match; the conservative fallback (fingerprint with >1 candidate members, or nav twin duration differs >5 s from the ext- id's) resolves to fiesta, not the wrong nav twin.

- [ ] **Step 7: Implement overlay** in the stream source-selection path (`stream_with_fallback` source ordering gains a nav-first term for `navidrome_instance` backends; no weight/boost changes — search positioning untouched), including the conservative fallback above.

- [ ] **Step 8: RED test — getSong merge**: `get_song` for a fiesta ext- id whose fingerprint has a nav twin merges `replayGain` from the nav member's getSong; no twin → response unchanged.

- [ ] **Step 9: Implement merge** in `browsing.rs::get_song` after `canon::apply`.

- [ ] **Step 10: Full cargo test suite**, expect PASS.

- [ ] **Step 11: Commit(s)** per coherent chunk ("fugue: navidrome overlay knobs", "fugue: debounced scan trigger + cache refresh", "fugue: nav-first stream overlay + getSong RG merge").

### Task 6: fugue.toml + deploy + end-to-end verification

**Files:**
- Modify: `/opt/stacks/music/fugue/fugue.toml` (VPS; add `navidrome_instance = true` to fiesta-dz/fiesta-yt backends)
- Modify: `music/compose.yaml` (fugue service environment: map `NAVIDROME_ADMIN_USER`/`NAVIDROME_ADMIN_PASSWORD` from .env)
- Test: live probes on VPS

**Interfaces:**
- Consumes: Task 5's fugue release (build → ghcr → compose pin per repo convention)
- Produces: the working overlay

- [ ] **Step 1: Build fugue, push release, pin digest in compose** (established local-build → ghcr → compose-pin process).

- [ ] **Step 2: Edit VPS fugue.toml** (`navidrome_instance = true` on fiesta-dz and fiesta-yt) and compose.yaml fugue environment (`NAVIDROME_ADMIN_USER`/`NAVIDROME_ADMIN_PASSWORD` mapped from .env, never echoed). Restart fugue; config loads (validation passes).

- [ ] **Step 3: First-play probe**: pick a dz song NOT in navidrome's catalog (search3 on 4533 confirms absence), play it through fugue `stream` endpoint with timing.
Expected: response completes; latency within ~6 s over the download; fugue logs show scan fired + nav member resolved for the SECOND play; second play's `getSong` (via wrapped ext- id) contains `replayGain` object.

- [ ] **Step 4: Enumeration probe**: fugue empty-query `search3` (songCount=500) returns the mounted dz+yt catalog (≫1 song); `getAlbumList2` non-empty.

- [ ] **Step 5: getSong RG probe**: `getSong` on fugue for the wrapped HELP!! dz id → `replayGain` present.

- [ ] **Step 6: Reaper + churn probe**: run cleanup.py DRY then REAL (a stale unkept file); confirm file deleted and, after next scan, its navidrome item gone.

- [ ] **Step 7: Ink verification (user gate)**: user reloads ink from server — reports > 1 song; HELP!! shows RG tags; Find finds catalog songs.

- [ ] **Step 8: Commit dockge-stacks** (compose pin + fugue.toml template if tracked).

### Task 7: post-wave bookkeeping

**Files:**
- Modify: `docs/wiki/` (wiki insights), `handoff.md` if tracked

- [ ] **Step 1: wiki_insights** — D1–D6 decisions with evidence (commit hashes of the fugue/fiesta changes), the StreamWhileDownloading=false verification, the dedup-fingerprint-overlay architecture fact, and the D5 keep-decision (ReplayGainTagger stays; navidrome RG authoritative for clients).

- [ ] **Step 2: wiki_finalize** + push.

- [ ] **Step 3: Update `music/open-issues-2026-12-30.md`**: RG-in-ink and enumeration issues resolved by this wave; url/id search-time indexing remains open (deferred).

## Notes

- Task 2's image build and Task 5's fugue build are the long poles; start Task 2's workflow dispatch before working on Task 5.
- The overlay's match key is fugue's existing `track_fingerprint` ("artist::album::title::track_number") — covers/rerecorded versions differ by album/track fields, keeping Review Focus #2 satisfiable. Conservative: if fingerprint has >1 candidate members or the nav member's duration differs >5 s from the ext- id's, fall through to fiesta (pinned by Task 5 Step 6's RED test).
- Fugue stream for nav members uses navidrome's static creds — navidrome backend in fugue.toml already carries static user/password (auth_mode static/internal per token-auth-fanout design).
