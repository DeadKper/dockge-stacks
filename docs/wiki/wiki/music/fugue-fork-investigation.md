---
title: Fugue fork investigation (2026-12-28)
type: investigation/summary
topic: music
summary: Root causes of the Feishin infinite-list bug in fugue, the fugue fork plan (relay auth, native login, list/search fixes), and stack-side follow-ups verified by live probes.
tags: [music, fugue, feishin, navidrome, debugging]
updated: 2026-12-28
sources: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
claims:
  - id: c1
    text: "DONE (fork commit 2b48b75). WAS: Fugue getAlbumList/getAlbumList2 forward ONLY the `type` param to backends (handlers build extra=[(\"type\",...) at lists.rs L51/L118), dropping genre/fromYear/toYear/size/offset. Feishin always sends genre= (byGenre) and fromYear/toYear= (byYear), so navidrome rejects with Subsonic error 10 'missing parameter' — 621 failures per param in 30h across 3 backends. Primary cause of the 'all backends failed' storm and the infinite-list symptom."
    status: resolved
    support: 0.85
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/lists.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c2
    text: "DONE (fork commit cc0d907: prefix-window fetch [0,offset+count), wire offset=0, raw-id dedup, slice; cache skipped when any offset>0). WAS: Fugue search3 ignores albumOffset/artistOffset/songOffset (0 grep hits); feishin paginated browse sends albumOffset=startIndex so 'view more' repeats page 0 — independent second cause. fiesta-dz also ignores offsets in its own search3 (page0==page2 verified); navidrome honors them."
    status: resolved
    support: 0.8
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/search.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c3
    text: "Fugue's merge_post_form_params middleware (POST form → query merge) WORKS — a local cargo repro proved extractors see body params; the param drop happens in the get_album_list2/get_album_list handlers when building extra_params, NOT the middleware. Fix is handler-only and inherited from all upstream variants (andvision v0.1.5/HEAD, mrboatsman HEAD, cenobitedk e8d8eb2)."
    status: verified
    support: 0.75
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/params.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c4
    text: "Navidrome user 'missael' password blob (80 chars) decrypts with the DEFAULT key (sha256 of 'just for obfuscation') to a 32-char plaintext; token auth against that plaintext works (ping → ok). Token-auth path healthy; no re-encryption fix needed."
    status: verified
    support: 0.75
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c5
    text: "CORRECTED 2026-12-29: the stale ADMIN_PASSWORD was in the music-cleanup CONTAINER's environment (created 2026-12-27 07:46, before the user's 2026-12-27 password fix) — the .env file itself was correct all along. Symptom: hourly navidrome getStarred2 error=40 (172.27.0.7, hourly at :46:47). Fix = docker compose up -d --force-recreate cleanup (done 2026-12-29; first pass succeeded: 4 candidates, enabled=False dry-run). CLEANUP_ENABLED=false so no deletion happens. Scope check: cleanup.py deletes ONLY /srv/music/streamed files (STREAMED_ROOT), never imported/ or navidrome-data/."
    status: resolved
    support: 1.0
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md, "docker inspect music-cleanup Created=2026-12-27T07:46:35Z; md5 of container env != md5 of /opt/stacks/.env value; post-recreate logs 'pass: 4 candidate(s), enabled=False'"]
    files: [../../..//music/cleanup/cleanup.py, ../../..//music/compose.yaml]
    reviewed: 2026-12-29
    last_checked: 2026-12-29
  - id: c6
    text: "Feishin server-type=Navidrome browses primarily via navidrome's NATIVE /api/* endpoints (x-nd-authorization Bearer JWT): 35 ndApiClient call sites vs 24 SubsonicController delegates. Native endpoints used: album (list/detail), artist, song, playlist (list/detail/:id/tracks), tag, genre, radio, user, queue (play-queue v2), share. Subsonic path is used for: stream/download URLs, cover art, ping/getServerInfo (features+serverVersion), getScanStatus/startScan, star/unstar, setRating, scrobble, search3, getMusicFolders, getFolder (getIndexes+getMusicDirectory), getUser, lyrics, play-queue v1 fallback, getSimilarSongs(-2), getArtistInfo2, getAlbumInfo2, getRandomSongs, getTopSongs, createInternetRadioStation, jukeboxControl."
    status: verified
    support: 0.75
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../feishin/src/renderer/api/navidrome/navidrome-controller.ts]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c7
    text: "Fugue does NOT route getMusicDirectory or startScan (fallback → ok-empty) but Feishin Navidrome-type flows need them (folders view subdirs + getSongsByFolder; sidebar rescan + tag-editor refreshItems). getIndexes IS routed (covers getFolder root). getUser is routed."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/mod.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c8
    text: "Navidrome POST /auth/login contract (fugue 1b must mirror): body {username, password} plaintext-compared against the decrypted DB password; response {id, name, username, isAdmin, subsonicSalt (3-byte hex), subsonicToken (md5(pw+salt)), token (JWT)}. JWT claims: sub=username, uid=user.ID, adm, epoch=token_epoch; exp=SessionTimeout (48h here); refreshed in-flight via X-ND-Authorization response header. Native /api auth = Bearer in x-nd-authorization; rejected if uid≠user.ID ('token issued for a different user') or epoch mismatch ('token revoked')."
    status: verified
    support: 0.8
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../navidrome/server/auth.go]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c9
    text: "Feishin Navidrome-type feature gating keys off ping.body.serverVersion via semver VERSION_INFO (0.48.0 SHARING, 0.55.0 BFR+TAGS, 0.57.0 SERVER_PLAY_QUEUE v2, 0.61.0 image uploads). Fugue reports serverVersion 0.1.0 → all these features resolve absent. If the fork ships native /api passthrough, spoof serverVersion ≥0.61.0 (or navidrome's real version) or BFR-role/tag/queue-v2 paths silently degrade."
    status: verified
    support: 0.75
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/response.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c10
    text: "Feishin Subsonic-path auth dialects: legacyAuth OFF → s=<12-char random salt>&t=md5(pw+salt), fresh per request, getUser.view as login probe; legacyAuth ON → p= plaintext URL-encoded (no hex/enc: variant in feishin). Both attach credentials to getCoverArt/stream URLs. Fork plan: validate client u/t/s by relaying to navidrome ping per request and pass client params verbatim to backends (password cannot be recovered from token auth)."
    status: verified
    support: 0.8
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../feishin/src/renderer/api/subsonic/subsonic-controller.ts]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c11
    text: "Navidrome password changes bump token_epoch, revoking all previously-minted JWTs for that user. After any password rotation, every stored credential copy (fugue.toml backends, music-cleanup .env, fiesta admin creds) must be updated or they 401. The 2026-12-27 password fix (re-stored plaintext, now 32 chars) is why cleanup's 24-char env value is stale."
    status: verified
    support: 0.8
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../navidrome/persistence/user_repository.go]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c12
    text: "Fugue's static-config auth currently WORKS against navidrome (auth ok method=token ×719). Deployed fugue's only real failures: dropped-params (c1), missing offsets (c2), unhandled /auth/login (1×), jukeboxControl (1× — feishin probe; navidrome 501s it too, cosmetic)."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c13
    text: "Feishin sends getAlbumList2 byYear/byGenre from home carousels (RELEASE_DATE, GENRES) and albums-library filters, always size=20&offset=0 first page; failing requests repeat every ~10-30s while the client is open → ~600/day per list type of error volume."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c14
    text: "Fugue's cache refresh (60s) syncs 0 artists/albums/tracks on all 3 backends because the navidrome library is EMPTY (0 albums, getGenres {}) and fiestas return no browsable artists. byGenre/byYear empty results are partly real (no library content) — but the missing-param bug would still break them even with content."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/cache/refresh.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c15
    text: "The 08:00-10:07 navidrome auth-fail storm (521 ping 401s) predates the current fugue container boot (10:16) and matches the pre-fix credential era. Current stack's only live auth-failure source is music-cleanup (stale .env password). listen-together and fiestas register players without auth failures."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c16
    text: "Navidrome JWT 'Native API: rejected token error=\"token issued for a different user\"' (36× at 08:51 on 2026-12-27) = a cached Feishin ndCredential JWT minted before the 08:13 JWT-secret recreation, carrying a uid from an older user id. CheckClaims rejects uid≠user.ID. Self-limiting: re-login mints a fresh token. Not a fugue/stack bug."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c17
    text: "mergesonic (superseded Go merger on 3015, main.go 413 lines) fans out ONLY search3 (JSON), star/unstar (per-ID split), playlist mutations (songId prefix routing), pins play-queue to navidrome; everything else passes to navidrome. Never handled getAlbumList2 merge or offsets; namespaces IDs with ext-deezer-/ext-youtubemusic- prefixes (regex). Reference for fugue namespacing; teardown candidate after the fugue fork works."
    status: verified
    support: 0.7
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/models.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c18
    text: "Fugue's merge_search_results dedups ONLY artists (by name via keep_richer_artist); albums and songs are concatenated and truncated with NO dedup. Combined with fiesta-dz ignoring offsets, naive offset handling would repeat Deezer items across pages. Reviewer B3: use a per-backend 'ignores offset' quirk and exclude such backends from fanout when offset>0."
    status: verified
    support: 0.8
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/subsonic/models.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c19
    text: "Fugue config BackendConfig.username/password are non-optional (no serde defaults); removing creds for passthrough backends fails config parse at startup. The fork must make them Option<String> validated as required only when auth=\"static\", and ship explicit auth=\"passthrough\" per backend rather than relying on a default heuristic (reviewer B4/N5)."
    status: verified
    support: 0.85
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../fugue/src/config.rs]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c20
    text: "Feishin's OpenSubsonic 'authenticate' calls getUser.view (not ping) and reads resp.body.user.adminRole/username; fugue's get_user fabricates that object. The relay refactor must keep get_user's fabricated response shape. Also: feishin reads `name` from the /auth/login zod schema (7 fields incl. name) — mirror the full navidrome contract (reviewer N1)."
    status: verified
    support: 0.75
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    files: [../../../feishin/src/renderer/api/subsonic/subsonic-api.ts]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c21
    text: "Deploy (user-taken decisions): one fork release ships 1a (pass-through token relay, per-request relay validation) + 1b (native login + JWT in-memory session) + 1c (list/search fixes incl. prefix-window fetch [0..offset+count) then slice, bounded ~1000; fiesta-dz excluded from offset>0 fanout). Fork under GitHub DeadKper (gh CLI, ssh), local docker build → ghcr.io/deadkper/fugue:<tag>, compose pins the tag, VPS pulls. Rust builds LOCAL only (VPS 2-core/4GB ~1.9GB free; laptop cargo 1.94.1, fugue release build ~1m44s)."
    status: user-stated
    support: 0.9
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
  - id: c22
    text: "Design review (fresh reviewer pass) verdict BLOCK with 4 blocking findings, all addressed in the design doc: B1 native /api/* passthrough needed for feishin-as-Navidrome browse (scope decision resolved: passthrough, fiestas single-source by construction); B2 prefix-window fetch contract (fetch [0,offset+count), slice [offset,offset+count)); B3 fiesta-dz offset-ignoring quirk (exclude when offset>0); B4 config migration (Option<String> creds + explicit auth mode). Non-blocking: name field in login response, JWT exp claim, short-TTL positive cache optional, api-key story = 'rejected unless static entry exists', explicit auth mode per backend, explicit auth.relay.url, fiesta relay+offset probes on the release checklist, ping serverVersion/openSubsonic population."
    status: verified
    support: 0.75
    evidence: [../../raw/sessions/2026-12-28-session-2026-12-28-174359.md]
    reviewed: 2026-12-28
    last_checked: 2026-12-28
files:
  - ../../../fugue/src/subsonic/lists.rs
  - ../../../fugue/src/subsonic/search.rs
  - ../../../fugue/src/subsonic/params.rs
  - ../../../fugue/src/subsonic/models.rs
  - ../../../fugue/src/config.rs
  - ../../../fugue/src/subsonic/mod.rs
  - ../../../fugue/src/subsonic/response.rs
  - ../../../fugue/src/cache/refresh.rs
  - ../../../feishin/src/renderer/api/navidrome/navidrome-controller.ts
  - ../../../feishin/src/renderer/api/subsonic/subsonic-controller.ts
  - ../../../navidrome/server/auth.go
  - ../../../navidrome/persistence/user_repository.go
---

# Fugue fork investigation (2026-12-28)

Root causes of the Feishin infinite-list bug in fugue, the fork plan, and stack-side follow-ups —
all verified by live probes on 2026-12-28 unless marked user-stated.

**Outcome (2026-12-29):** the fork shipped and is user-confirmed —
`ghcr.io/deadkper/fugue:v0.2.0-music.6`, branch music-relay (17 commits e8d8eb2..7904bf3).
OpenSubsonic is the primary client surface. Phase 3b (native `/api/*` browse) was **dropped by
user decision** — the OpenSubsonic entry is complete; `/auth/login` stays shipped because the
session-token fallback (resolve_session_creds, commit 7904bf3) that fixed Feishin search lives
there. Future Jellyfin integration = a new fugue backend, client unaffected. Navidrome-type
entry's home carousels 404 on `/api/album`/`/api/playlist`/`/api/tag` by design (harmless).

## The two root causes (infinite-list) — both FIXED

1. **Dropped params (c1, fixed 2b48b75):** `get_album_list2`/`get_album_list` build `extra=[("type", ...)]` only.
   Feishin always sends `genre=`/`fromYear=&toYear=` → navidrome error 10. ~621 failures per param
   in 30h. The POST-form middleware is innocent (c3): local cargo repro proved extractors see body
   params; the drop is in the handlers.
2. **Missing offsets (c2, fixed cc0d907):** `search3` ignores `albumOffset/artistOffset/songOffset`; feishin
   paginated browse sends `albumOffset=startIndex` → page 0 forever.
   `merge_search_results` dedups only artists (c18), so the fix needs a per-backend
   "ignores offset" quirk (fiesta-dz) excluded from offset>0 fanout, and a prefix-window fetch
   contract: fetch `[0, offset+count)` per backend, merge/dedup/sort, slice `[offset, offset+count)`.

## Auth facts

- Navidrome password blob decrypts with the DEFAULT key to 32-char plaintext; token auth healthy (c4).
- Feishin Subsonic dialects (c10): token `s/t=md5(pw+salt)` per request, or `p=` plaintext.
- Navidrome `/auth/login` contract (c8): response `{id, name, username, isAdmin, subsonicSalt,
  subsonicToken, token}`; JWT claims sub/uid/adm/epoch, exp=SessionTimeout, refreshed in-flight.
  Fugue mirrors the shape with opaque 24h sessions (2ec1d84); subsonicToken/subsonicSalt derive
  from the session password so Feishin's Subsonic-path search resolves to plaintext creds
  (7904bf3, see gotchas/gotcha-subsonic-token-auth-feishin-sends.md).
- Password rotation bumps `token_epoch` → all stored credential copies must be rotated too (c11).
- The 08:51 "token issued for a different user" storm was a stale pre-reboot JWT; self-limiting (c16).

## Fork plan and deploy — SHIPPED (v0.2.0-music.6)

- One release: 1a pass-through token relay (validate client u/t/s by relaying to navidrome ping per
  request; pass client params verbatim to backends) + 1b native login/session + 1c list/search
  fixes (c21). All shipped and user-confirmed.
- Deploy: fork under DeadKper, local docker build → ghcr.io/deadkper/fugue:<tag>, compose pins tag,
  VPS pulls. Rust builds LOCAL only (VPS too small) (c21).
- Config migration trap (c19): `BackendConfig.username/password` are non-optional — make them
  `Option<String>`, require only for `auth="static"`, ship explicit `auth="passthrough"` per
  backend, and require explicit `auth.relay.url`. DONE (dcf2ec5, auth_mode 3-values).
- Feishin-as-Navidrome native `/api/*` passthrough (c6): DROPPED as unnecessary (OpenSubsonic is
  the client surface, user decision 2026-12-29). Feature gating keys off `serverVersion` —
  report_version 0.66.0 shipped (1bb86d2) (c9).
- Unrouted endpoints feishin still needs: `getMusicDirectory`, `startScan` (c7) — still unrouted,
  harmless ok-empty fallback observed so far on the OpenSubsonic entry.
- Keep `get_user`'s fabricated user object (feishin authenticate = getUser.view) and include `name`
  in the login response (c20). DONE.

## Stack follow-ups (not part of the fork)

- music-cleanup: the stale ADMIN_PASSWORD was in the CONTAINER env (created before the password
  fix), not the .env file — force-recreated 2026-12-29, first pass OK (dry-run, 4 candidates) (c5).
  RESOLVED.
- The 08:00-10:07 auth-fail storm predates the current fugue boot — historical (c15).
- mergesonic teardown (handoff step 3) — STILL OPEN.

## Sources

- Raw session capture: `../../raw/sessions/2026-12-28-session-2026-12-28-174359.md`
- Design doc: `/tmp/pi/8fac1a39d299384be2e414be2c7ecd58/specs/2026-12-28-fugue-fork-design.md`
- Design review: `/tmp/pi/8fac1a39d299384be2e414be2c7ecd58/reviews/design-review.md`
