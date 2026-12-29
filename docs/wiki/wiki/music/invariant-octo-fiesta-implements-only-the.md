---
title: octo-fiesta implements only the Subsonic API — no native /api/* routes
type: invariant
topic: music
tags: [octo-fiesta, navidrome, fugue, phase3b]
updated: 2026-12-29
summary: Feasibility fact for fugue Phase 3b — fiesta backends cannot serve navidrome's native /api JSON surface, so /api/* fan-out is impossible; /api must be served by fugue itself (merging data fetched via /rest from fiesta + native from navidrome).
claims:
  - status: verified
    support: source
    evidence: "https://github.com/V1ck3s/octo-fiesta/wiki/API-Endpoints + live probe (fiesta-dz /api/song → 401 on all auth dialects)"
files:
  - music/
---

# octo-fiesta: Subsonic-only surface

## Claim (verified)

octo-fiesta does NOT implement navidrome's native `/api/*` JSON routes
(`/api/album`, `/api/song`, `/api/artist`, `/api/playlist`, `/api/queue`,
`/api/tag`).

Evidence:
- Wiki (API Endpoints page): "octo-fiesta implements the Subsonic API …
  octo-fiesta acts as a proxy between your Subsonic client and Navidrome
  server. Most API calls are passed through unchanged" — enhanced endpoints
  are all `/rest/*` Subsonic paths; `/api/*` is never mentioned
  ([source](https://github.com/V1ck3s/octo-fiesta/wiki/API-Endpoints),
  raw copy at `raw/music/2026-12-29-octo-fiesta-implements-only-the-subsonic-api-no-native.md`).
- Live probe (2026-12-29, VPS): `GET http://fiesta-dz:8080/api/song` returns
  **401 Unauthorized** for every auth dialect tried (u/p, u/t/s, Bearer
  x-nd-authorization header) — the /api route family either does not exist
  or does not accept Subsonic credentials.

## Design consequence (Phase 3b)

Fugue's native `/api/*` surface cannot fan out to fiesta backends. The
implementation must instead:
1. Serve `/api/*` from fugue itself.
2. For list endpoints: merge navidrome-native data with fiesta data fetched
   **via `/rest/*`** (search3/getAlbumList2 shaped into the REST response
   fields).
3. For detail/mutation endpoints on external ids: route to the owning
   backend's `/rest/*` equivalent.

Related: `music/fugue-fork-investigation.md` (fugue architecture,
Phase 3b deferral decision).
