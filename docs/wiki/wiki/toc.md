# Wiki TOC

> 18 pages across 3 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 7 | [toc/gotchas.md](toc/gotchas.md) |
| music | 10 | [toc/music.md](toc/music.md) |
| patterns | 1 | [toc/patterns.md](toc/patterns.md) |

## Recently updated
- [Fugue cache refresh 401s on passthrough backends (by design)](gotchas/fugue-cache-refresh-401-passthrough.md) — fugue's internal cache refresh cannot authenticate to passthrough fiesta backends (source=Internal → no relayable creds → 401); pre-existing since v0.2.5-R1 start. Stale cache answers repeated queries. (2026-12-30)
- [Fugue star fanout with wrapped ext- ids no-ops](gotchas/fugue-star-fanout-wrapped-ids-noop.md) — Starring through fugue with the wrapped base64 id returns ok but never downloads or stars; direct star on fiesta-yt with the plain ext- id works. ink-music pins need a fugue-side fix. (2026-12-30)
- [Ranking simulations need the real OSA Damerau, not difflib](gotchas/ranking-simulations-need-real-osa.md) — Offline ranking simulations must replicate relevance.rs's OSA Damerau exactly; difflib.SequenceMatcher gave good↔code = 0.75 vs the real 0.25 and sent the artist-floor diagnosis down a wrong path. (2026-12-30)
- [Fugue ranked search3 merges](music/fugue-ranked-search3-merges.md) — How fugue v0.2.1's ranked search3 merge works: RRF + text bridge, run decay, cover guard, artist-card inheritance, and the two bugs caught while landing it. (2026-12-30)
- [Open issues 2026-12-30 (RG-in-ink, empty browse, direct/ plan)](music/open-issues-2026-12-30.md) — Open work after v0.2.5-R1 + single shared fiesta image — RG tags not applied by ink-music (4-hypothesis matrix), ink-music empty-library browse (enumeration gap, may self-resolve via navidrome once direct/ lands), yt direct/ plan parked, small leftovers. (2026-12-30)
