# Wiki TOC

> 11 pages across 2 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 3 | [toc/gotchas.md](toc/gotchas.md) |
| music | 8 | [toc/music.md](toc/music.md) |

## Recently updated
- [TagLib M4A reads must go through GetTag(TagTypes.Apple)](gotchas/taglib-m4a-combinedtag-not-appletag.md) — file.Tag on an M4A is a CombinedTag; casting it to AppleTag returns null and tag reads silently return nothing. (2026-12-29)
- [LDAP pivot investigation (2026-12-29)](music/investigation-ldap-pivot-paths.md) — Investigation for handoff step 5 — navidrome has no native LDAP; three real paths exist. RESOLVED 2026-12-29 evening: D1 = status quo (declined all paths; see comparison-ldap-path-A-vs-B.md decision history — fork's auth model breaks Subsonic token/p= for LDAP users by design). (2026-12-29)
- [LDAP pivot path comparison — A (joestump fork) vs B (OIDC plugin + Authelia)](music/comparison-ldap-path-A-vs-B.md) — Side-by-side of the two viable paths for authenticating navidrome against lldap. SUPERSEDED 2026-12-29 (evening): path A was selected, then DECLINED after the fork's auth model was read from source — LDAP-backed users lose Subsonic token + p= auth (fork clears their stored password by design), so the 3-user stack gains little vs the fork-maintenance cost. D1 final = status quo (local users); revisit only if password rotation becomes a real pain. (2026-12-29)
- [Mergesonic teardown (2026-12-29)](music/decision-mergesonic-teardown.md) — mergesonic (3015 Go merger, superseded by the fugue fork) removed from compose and deleted from the VPS after evidence of zero client usage; source archived under docs/wiki/raw/mergesonic/; a stray password-echo transcript file was also removed. (2026-12-29)
- [music/decisions-2026-12-29-cleanup-backup-ldap.md](music/decisions-2026-12-29-cleanup-backup-ldap.md) — (no summary) (2026-12-29)
