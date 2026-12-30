# Wiki TOC

> 13 pages across 2 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 4 | [toc/gotchas.md](toc/gotchas.md) |
| music | 9 | [toc/music.md](toc/music.md) |

## Recently updated
- [Ranking simulations need the real OSA Damerau, not difflib](gotchas/ranking-simulations-need-real-osa.md) — Offline ranking simulations must replicate relevance.rs's OSA Damerau exactly; difflib.SequenceMatcher gave good↔code = 0.75 vs the real 0.25 and sent the artist-floor diagnosis down a wrong path. (2026-12-30)
- [Fugue ranked search3 merges](music/fugue-ranked-search3-merges.md) — How fugue v0.2.1's ranked search3 merge works: RRF + text bridge, run decay, cover guard, artist-card inheritance, and the two bugs caught while landing it. (2026-12-30)
- [Token-auth fanout fix (fugue v0.2.5-R1)](music/token-auth-fanout-v025.md) — Token clients' u/t/s forward verbatim to passthrough backends; fiesta validates md5(its pw + client salt) — same navidrome password everywhere. /auth/login permanently removed. (2026-12-30)
- [gotchas/deploy-image-tags-and-registry.md](gotchas/deploy-image-tags-and-registry.md) — (no summary) (2026-12-29)
- [gotchas/gotcha-subsonic-token-auth-feishin-sends.md](gotchas/gotcha-subsonic-token-auth-feishin-sends.md) — (no summary) (2026-12-29)
