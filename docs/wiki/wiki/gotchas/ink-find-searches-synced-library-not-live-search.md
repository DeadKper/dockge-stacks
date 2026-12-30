---
title: "ink-music Find ranks the synced library copy, not a live server search"
type: architecture
topic: gotchas
summary: ink's Find page never sends live search3 to the server; it ranks the on-phone copy built by empty-query search3 + getAlbumList2 at sync. Server-side enumeration gaps therefore cap what ink can find.
tags: [ink-music, fugue, search3, enumeration, subsonic]
updated: 2026-12-30
claims:
  - id: find-ranks-synced-copy
    status: verified
    support: ink-music source read 2026-12-30
    evidence: >
      ../ink-music app/src/main/java/app/ink/music/Server.kt:159-230 (sync(): empty-query search3
      paging L193, getAlbumList2 L174) + Main.kt:3060-3066 (Find ranks FoundIn built from
      Library.songs = the synced copy). Live online asks are tubeFound/Spotify/stations only.
files:
  - ../ink-music
---

## The mechanism

ink's Find page (typed search) does **not** call the server per keystroke:

1. At sign-in / refresh, `Server.sync()` (Server.kt:159-230) pulls the
   whole server library by paging **empty-query `search3`**
   (songCount=500) plus `getAlbumList2` for record artists, and stores
   it on the phone (`Library.putServer`).
2. The Find page (`Main.kt:3060-3066`) folds that local copy
   (`FoundIn.of`) and ranks it client-side (`Search.ranked`) as you type.
3. The only *live* search asks ink makes are its online sources:
   integrated YouTube Music (`tubeFound`), Spotify (if signed in), and
   stations. The server is never queried live for typed text.

## Consequence

What ink can find from "your server" is capped by what the server can
**enumerate** (empty-query search3). A song that only exists behind a
live search3 answer (fiesta's dz/yt ext- ids) is invisible to ink's Find
until it becomes a navidrome item.

Confirmed end-to-end 2026-12-30: "whispers in the dark" in ink showed
only integrated YT Music results; fugue's live search3 returns 20 songs,
but fugue's *enumeration* (empty-query search3 / getAlbumList2) returns
only navidrome's 1 pinned song (Roki) — because fugue's cache refresh to
passthrough fiestas 401s by design (see
`fugue-cache-refresh-401-passthrough.md`). ink is working correctly;
the fix is fugue-side (enumeration/refresh auth), not ink's parser.
This closes the "payload shape" and "ink parser" hypotheses of the
handoff's enumeration issue — the gap is server-side enumeration, exactly
as predicted in `music/open-issues-2026-12-30.md`.
