---
title: Token-auth fanout fix (fugue v0.2.5-R1)
type: gotcha
topic: music
summary: Token clients' u/t/s forward verbatim to passthrough backends; fiesta validates md5(its pw + client salt) — same navidrome password everywhere. /auth/login permanently removed.
tags: [fugue, auth, subsonic, token, v025]
updated: 2026-12-30
claims:
  - id: c1
    status: verified
    support: [commit ad5f6f4, "fugue/src/proxy/backend.rs ClientAuth::Token + build_url Verbatim path", "live probe 2026-12-30: token search roki → 3/3 fanout, 23 artists / 3 songs; token stream → 200 audio/flac"]
    text: >-
      Token-authed clients' u/t/s are forwarded VERBATIM to passthrough
      backends (fiesta validates md5(its stored pw + client salt) — all
      backends share the navidrome password). Previously token auth mapped
      to ClientAuth::ApiKey → AuthSource::None → passthrough 401 → only
      navidrome contributed → empty results for every token-authed client
      (Feishin-OpenSubsonic, Symfonium, ink-music). apiKey (nds_) clients
      keep the loud AuthSource::None error. /auth/login stays permanently
      removed (user decision: no navidrome endpoint on a Subsonic server).
files:
  - ../../fugue/src/proxy/backend.rs
  - ../../fugue/src/subsonic/auth.rs
---

# Token-auth fanout fix (fugue v0.2.5-R1)

Tag `v0.2.5-R1` (commit `ad5f6f4`). Suite 96/96.

Probe matrix after deploy (2026-12-30, clean upstream fiestas):

| Request | fugue v0.2.4-R1 | v0.2.5-R1 |
|---|---|---|
| search `u/t/s` token | 0 results | 23 artists / 3 songs, fanout 3/3 |
| stream `u/t/s` token | 401 | 200 audio/flac |
| search `p=enc:` | worked | unchanged |
| apiKey | loud error | unchanged |

## Related gotchas

- **octo-fiesta upstream v0.12 has no library enumeration** (getArtists /
  getAlbumList2 / empty-query search3 all empty even on clean upstream).
  Clients building their library via the empty-query search3 idiom
  (ink-music `Server.kt:193`; Symfonium likewise) still see an empty
  library through fugue — separate open issue, token forwarding does not
  fix it.
- **fiesta-dz bind-mount inode gotcha**: deleting and recreating
  `/srv/music/streamed/deezer` on the host while the container runs leaves
  the container on the old mount inode; downloads fail with
  `FileNotFoundException` and streams 500 until `mkdir -p` +
  `docker restart fiesta-dz`. Hit during the 2026-12-30 clean-slate
  cleanup.
