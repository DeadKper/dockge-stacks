# Wiki TOC

> 17 pages across 3 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
| :------ | :----- | :------ |
| gotchas | 6 | [toc/gotchas.md](toc/gotchas.md) |
| music | 10 | [toc/music.md](toc/music.md) |
| patterns | 1 | [toc/patterns.md](toc/patterns.md) |

## Recently updated
- [Ranking simulations need the real OSA Damerau, not difflib](gotchas/ranking-simulations-need-real-osa.md) — Offline ranking simulations must replicate relevance.rs's OSA Damerau exactly; difflib.SequenceMatcher gave good↔code = 0.75 vs the real 0.25 and sent the artist-floor diagnosis down a wrong path. (2026-12-30)
- [Fugue ranked search3 merges](music/fugue-ranked-search3-merges.md) — How fugue v0.2.1's ranked search3 merge works: RRF + text bridge, run decay, cover guard, artist-card inheritance, and the two bugs caught while landing it. (2026-12-30)
- [Open issues 2026-12-30 (RG-in-ink, empty browse, direct/ plan)](music/open-issues-2026-12-30.md) — Open work after v0.2.5-R1 + single shared fiesta image — RG tags not applied by ink-music (4-hypothesis matrix), ink-music empty-library browse (enumeration gap, may self-resolve via navidrome once direct/ lands), yt direct/ plan parked, small leftovers. (2026-12-30)
- [Token-auth fanout fix (fugue v0.2.5-R1)](music/token-auth-fanout-v025.md) — Token clients' u/t/s forward verbatim to passthrough backends; fiesta validates md5(its pw + client salt) — same navidrome password everywhere. /auth/login permanently removed. (2026-12-30)
- [Patch isolation: feature class + small wiring (octo-fiesta patches)](patterns/patch-isolation-feature-class-plus-wiring.md) — User convention for octo-fiesta patches — a new self-contained class/module carries the feature logic and upstream code gets only small wiring hooks, so debugging splits into wiring vs feature. (2026-12-30)
