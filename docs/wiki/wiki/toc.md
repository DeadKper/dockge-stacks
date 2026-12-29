# Wiki TOC

> 9 pages across 2 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 2 | [toc/gotchas.md](toc/gotchas.md) |
| music | 7 | [toc/music.md](toc/music.md) |

## Recently updated
- [LDAP pivot investigation (2026-12-29)](music/investigation-ldap-pivot-paths.md) — Investigation for handoff step 5 — navidrome has no native LDAP; three real paths exist. RESOLVED 2026-12-29 evening: D1 = status quo (declined all paths; see comparison-ldap-path-A-vs-B.md decision history — fork's auth model breaks Subsonic token/p= for LDAP users by design). (2026-12-29)
- [LDAP pivot path comparison — A (joestump fork) vs B (OIDC plugin + Authelia)](music/comparison-ldap-path-A-vs-B.md) — Side-by-side of the two viable paths for authenticating navidrome against lldap. SUPERSEDED 2026-12-29 (evening): path A was selected, then DECLINED after the fork's auth model was read from source — LDAP-backed users lose Subsonic token + p= auth (fork clears their stored password by design), so the 3-user stack gains little vs the fork-maintenance cost. D1 final = status quo (local users); revisit only if password rotation becomes a real pain. (2026-12-29)
- [Mergesonic teardown (2026-12-29)](music/decision-mergesonic-teardown.md) — mergesonic (3015 Go merger, superseded by the fugue fork) removed from compose and deleted from the VPS after evidence of zero client usage; source archived under docs/wiki/raw/mergesonic/; a stray password-echo transcript file was also removed. (2026-12-29)
- [octo-fiesta implements only the Subsonic API — no native /api/* routes](music/invariant-octo-fiesta-implements-only-the.md) — Feasibility fact for fugue Phase 3b — fiesta backends cannot serve navidrome's native /api JSON surface, so /api/* fan-out is impossible; /api must be served by fugue itself (merging data fetched via /rest from fiesta + native from navidrome). (2026-12-29)
- [OpenSubsonic is fugue's complete client surface; /api dropped](music/decision-opensubsonic-only-client-surface.md) — User decision 2026-12-29 — fugue stays Subsonic-API-only; the OpenSubsonic client entry is the primary and complete surface; Phase 3b native /api browse dropped; /auth/login retained for the session-token fallback. (2026-12-29)
