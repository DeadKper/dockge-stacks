# Spotify Ranking Oracle for fugue — Design (2026-12-30)

Status: design agreed in loop; plan not yet written.
Related: wiki decision record `docs/wiki/wiki/music/decision-spotify-ranking-oracle-2026-12-30.md`,
handoff.md §4 (Tidal+Qobuz, parked).

## Goal

Make fugue's search3 behave like Spotify's search: Spotify's catalog and
ranking quality become the ordering ground truth, while all audio comes
from existing sources. No Spotify audio is ever downloaded or played.

## Decisions (ledger, final)

| # | Decision |
|---|----------|
| D1 | Spotify is a **rank-only metadata oracle backend**: contributes search ranks to the ranked merge; never downloads, never surfaces playable entries. Not an octo-fiesta backend. |
| D2 | **No gating.** Soft gate and hard gate both rejected. Unmatched entries surface via existing text scoring; Spotify's entire influence = its backend weight/boost (config knobs, high default). |
| D3 | **Trust tiers are pure weights**: navidrome + deezer high trust, yt low trust. No second-pass yt querying. |
| D4 | **Direct Spotify ripping rejected** (ban wave post Anna's Archive dump Dec 2025; librespot/zotify 403-broken since 2026-03). Spotify Web API metadata search only. |
| D5 | **Search-level near-dup dedup**: collapse same-fingerprint songs (±duration) inside search3 merge; duration-label non-collapsed siblings. Reuses `dedup/matcher.rs track_fingerprint` (read-only; library dedup untouched). |
| D6 | **Tidal + Qobuz backends parked** (handoff.md §4, future plan). |

## Architecture

1. **Spotify backend in fugue** (`src/proxy/` + `src/config.rs`):
   - New backend kind `spotify` (or `rank_only = true` flag on a generic
     external backend). Sourced from `SpotifyWebApi`:
     - Auth: client-credentials flow, app id/secret from env/config.
     - Endpoint: `GET /v1/search?type=track&limit=N&q=<query>`.
     - Returns track entries shaped like Subsonic search3 songs
       (title, artist, album, duration) with a synthetic namespace so
       they can flow through `merge_search_results_ranked` unchanged.
   - Config knobs (fugue.toml `[backends]`): `weight`, `search_boost`
     (same fields as other backends; defaults high).
   - Failure mode: Spotify down/unconfigured/unauthenticated → backend
     is skipped silently and search falls back to today's exact
     behavior (v0.2.5-R1 merge). This is the toggle-off path too.

2. **Oracle anchoring in the ranked merge** (`src/subsonic/models.rs`):
   - The spotify backend declares `search_sorted_by = "relevance"` so
     its ranks carry RRF signal like any relevance backend.
   - Because D2 = no gating, no new merge logic is required for the
     oracle role: its high weight + text-bridge score of matched songs
     lift the right entries. The spotify entries themselves reach the
     output list and MUST be filtered before response assembly (they
     have no playable source). Filter rule: drop entries whose
     namespace is the spotify backend from songs/albums; retain their
     ranking contribution. (Exact dedup-best interplay specified at
     plan time.)

3. **Duration-bucket dedup in search3** (`models.rs` merge + reuse of
   `dedup/matcher.rs`):
   - Fingerprint = `track_fingerprint(artist_key, album, title,
     track_number)` extended with a duration bucket: ±1s absolute
     OR ±1.5% relative (same bucket).
   - Collapse within search3 merge after scoring, before slicing:
     keep highest-scored member of each fingerprint bucket (tie →
     lower backend index).
   - Non-collapsed siblings that share fingerprint but differ in more
     than the bucket (explicit/remaster variants) get a duration
     suffix label ` (M:SS)` client-visibly, only when a sibling
     exists.
   - Library-level dedup data untouched (read-only reuse of the
     matcher functions).

4. **Tests** (RED first, per repo discipline):
   - Oracle backend: unauthenticated → skipped, results unchanged
     from v0.2.5-R1 baseline; authenticated → matched song rises to
     top with high default weight.
   - Playable filter: no spotify-namespace entries in output.
   - Dedup: dz+yt same-song entries collapse; ±1s duration variants
     collapse; explicit-vs-album variants survive with duration label.
   - Regression: full existing 88-test suite green.

## Prereqs (plan-phase validation)

- Spotify developer app (client id/secret) exists — user action; plan
  gates deployment on it.
- Rate-limit budget: search endpoint limits per app; fugue search3
  adds one upstream call (acceptable latency ~200–500ms, cacheable
  later if needed — not in v1).

## Out of scope (v1)

- Tidal/Qobuz backends (parked, handoff.md §4).
- ISRC-based matching (needs per-track GET; text matching only).
- Spotify playlist import.
- Any response caching of spotify search (add only if rate limits bite).
