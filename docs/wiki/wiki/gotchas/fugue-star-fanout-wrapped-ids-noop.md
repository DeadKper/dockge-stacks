---
title: "Fugue star fanout with wrapped ext- ids no-ops"
type: gotcha
topic: gotchas
summary: Starring through fugue with the wrapped base64 id returns ok but never downloads or stars; direct star on fiesta-yt with the plain ext- id works. ink-music pins need a fugue-side fix.
tags: [fugue, octo-fiesta, star, yt-direct, ink-music]
updated: 2026-12-30
claims:
  - id: star-fanout-noop
    status: verified
    support: VPS probe 2026-12-30
    evidence: >
      star via fugue (3016) with id=MjpleHQteW91dHViZW11c2ljLXNvbmctQTJCa2RER192bzQ → status ok,
      zero fiesta-yt log activity, no file. Direct star on fiesta-yt (3011) with
      ext-youtubemusic-song-A2BkdDG_vo4 → download to direct/, navidrome native item.
raw: ../../raw/sessions/2026-12-30-session-2026-12-30-230202.md
files:
  - ../fugue
---

# Fugue star fanout with wrapped ext- ids no-ops

Probed on the VPS 2026-12-30 (yt-direct deployment):

- `star` via **fugue** (port 3016) with the wrapped id fugue hands out in
  `search3` (`MjpleHQteW91dHViZW11c2ljLXNvbmctQTJCa2RER192bzQ` =
  base64 of `2:ext-youtubemusic-song-A2BkdDG_vo4`) → returns `ok`, but
  fiesta-yt logs show no request, no download, nothing starred.
- `star` **directly on fiesta-yt** (port 3011) with the plain id
  `ext-youtubemusic-song-A2BkdDG_vo4` → `DownloadSongToPermanentAsync`
  fires, file lands in `direct/<Artist>/<Album>/`, navidrome gets a
  native item after scan.

## Consequence

**ink-music stars through fugue**, so client-side pinning
(star → library) does not work until fugue unwraps/wraps the id
correctly when fanning out `star`/`unstar` to fiesta backends. This is a
fugue-side fix (decode the wrapped form before fanout, or forward
verbatim); the yt-direct fiesta patch itself is unaffected.

Related: the same session confirmed direct-side pinning works — see
`music/open-issues-2026-12-30.md` for the remaining ink-music gate.
