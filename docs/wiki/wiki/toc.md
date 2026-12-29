# Wiki TOC

> 11 pages across 2 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 3 | [toc/gotchas.md](toc/gotchas.md) |
| music | 8 | [toc/music.md](toc/music.md) |

## Recently updated
- [Fugue ranked search3 merges](music/fugue-ranked-search3-merges.md) — How fugue v0.2.1's ranked search3 merge works: RRF + text bridge, run decay, cover guard, artist-card inheritance, and the two bugs caught while landing it. (2026-12-30)
- [gotchas/deploy-image-tags-and-registry.md](gotchas/deploy-image-tags-and-registry.md) — (no summary) (2026-12-29)
- [gotchas/gotcha-subsonic-token-auth-feishin-sends.md](gotchas/gotcha-subsonic-token-auth-feishin-sends.md) — (no summary) (2026-12-29)
- [TagLib M4A reads must go through GetTag(TagTypes.Apple)](gotchas/taglib-m4a-combinedtag-not-appletag.md) — file.Tag on an M4A is a CombinedTag; casting it to AppleTag returns null and tag reads silently return nothing. (2026-12-29)
- [LDAP pivot investigation (2026-12-29)](music/investigation-ldap-pivot-paths.md) — Investigation for handoff step 5 — navidrome has no native LDAP; three real paths exist. RESOLVED 2026-12-29 evening: D1 = status quo (declined all paths; see comparison-ldap-path-A-vs-B.md decision history — fork's auth model breaks Subsonic token/p= for LDAP users by design). (2026-12-29)
