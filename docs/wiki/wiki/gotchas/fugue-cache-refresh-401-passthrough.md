---
title: "Fugue cache refresh 401s on passthrough backends (by design)"
type: gotcha
topic: gotchas
summary: fugue's internal cache refresh cannot authenticate to passthrough fiesta backends (source=Internal → no relayable creds → 401); pre-existing since v0.2.5-R1 start. Stale cache answers repeated queries.
tags: [fugue, octo-fiesta, cache, auth, passthrough]
updated: 2026-12-30
claims:
  - id: refresh-401-by-design
    status: verified
    support: VPS fugue logs 2026-12-30 + fugue source
    evidence: >
      docker logs fugue: "cache refresh failed for backend fiesta-*: HTTP 401" every cycle since
      container start 00:59 (old image f22af869, before yt-direct deploy). Source:
      ../fugue/src/proxy/backend.rs build_url — Passthrough + AuthSource::Internal →
      "no relayable client credentials" → Creds::Empty.
raw: ../../raw/sessions/2026-12-30-session-2026-12-30-230202.md
files:
  - ../fugue/src/proxy/backend.rs
---

# Fugue cache refresh 401s on passthrough backends (by design)

fugue's cache refresh makes **internal** calls (no client context). For
`auth_mode = "passthrough"` backends the credential source is the
client's own u/t/s; an internal call has none, so fugue sends empty
credentials and fiesta 401s. Logged every refresh cycle:

```text
ERROR cache refresh failed for backend fiesta-dz: HTTP 401 Unauthorized
ERROR backend fiesta-yt is passthrough but call has no relayable client
      credentials (source=Internal); misconfigured caller or api-key client
```

Verified pre-existing: identical failures on the OLD image (f22af869)
since fugue container start 00:59, hours before the yt-direct deploy —
**not caused by the yt-direct patch**.

## Fallout

- The search cache only ever contains navidrome data; once a query term
  is cached, repeated queries return stale (navidrome-only) answers —
  e.g. `roki` returned 3 songs live on first probe, then 1 from cache.
- Cold queries / offset queries bypass the stale page and fan out live
  (dz + yt ext- ids present), so the backends themselves are healthy.

## Fix direction (fugue-side)

Either give fugue's internal identity relayable credentials for fiestas
(they validate md5(shared pw + salt)), or make refresh fall back to
client-authenticated refresh piggybacked on real client traffic.
