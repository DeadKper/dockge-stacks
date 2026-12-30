---
title: "Fugue refresh 401 blocks the navidrome overlay"
type: gotcha
topic: gotchas
summary: "Passthrough cache-refresh 401 was benign until the overlay made fiesta catalog caching load-bearing; fix is refresh_auth() with env admin creds."
tags: [music, fugue, overlay, cache]
updated: 2026-12-30
files:
  - ../fugue/src/cache/refresh.rs
  - ../fugue/src/proxy/backend.rs
claims:
  - id: refresh-401-blocks-overlay
    status: verified
    support: live-probe
    evidence:
      - kind: file
        ref: ../fugue/src/cache/refresh.rs
      - kind: commit
        ref: "fugue@36bf456"
      - kind: command
        ref: "sqlite3 fugue.db: tracks/dedup_members held only backend_idx=0 rows while refresh logs showed fiesta-dz/fiesta-yt HTTP 401 every cycle"
---

Fugue's cache refresh signed every request with `AuthSource::Internal`, which resolves to empty
creds for passthrough backends → every fiesta `getIndexes` 401'd. This was documented as benign
(gotcha: fugue-cache-refresh-401-passthrough — "cache holds navidrome-only data") until the
navidrome-catalog-overlay feature made fiesta catalog caching load-bearing.

Failure chain observed live (fugue v0.2.6-R1 build 4 probes, 2026-12-30):

1. `tracks` and `dedup_members` contained only backend_idx=0 (navidrome) rows — fiesta catalogs never cached.
2. `dedup::matcher` groups from the `tracks` table, so cross-backend groups could never form.
3. `find_nav_twin` therefore logged "found 0 nav candidates; refusing to pick" for every fiesta id → overlay dead.

Fix (fugue commit `36bf456`): `BackendClient::refresh_auth()` returns `AuthSource::Internal` for
static/internal backends and `AuthSource::Override` with the dedicated env admin creds
(`NAVIDROME_ADMIN_USER`/`NAVIDROME_ADMIN_PASSWORD`) for passthrough backends; `main.rs` attaches
those creds to passthrough downloaders as well as scan targets. This works because octo-fiesta
validates forwarded credentials by pinging navidrome with them — any valid navidrome creds pass.

After deploy, live verification: fiesta-dz cached 17 albums/104 tracks, fiesta-yt 79 tracks, a
3-backend dedup group formed, and a second play logged `stream overlay … -> navidrome twin on
navidrome`.
