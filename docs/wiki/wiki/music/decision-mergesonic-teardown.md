---
title: Mergesonic teardown (2026-12-29)
type: decision
topic: music
tags: [mergesonic, fugue, teardown]
updated: 2026-12-29
summary: "mergesonic (3015 Go merger, superseded by the fugue fork) removed from compose and deleted from the VPS after evidence of zero client usage; source archived under docs/wiki/raw/mergesonic/; a stray password-echo transcript file was also removed."
sources: [../raw/sessions/2026-12-29-session-2026-12-29-175853.md]
claims:
  - id: t1
    text: "mergesonic torn down 2026-12-29. Evidence of zero client usage: 48h container logs = 3 lines (own startup + 2 reverse-proxy EOF noise), no established TCP connections on 3015. Compose block removed in commit 2d32718; VPS reset to origin/music-jam-stack and stack recreated — all 6 remaining services green, fugue ping ok, port 3015 freed."
    status: verified
    support: 1
    evidence: [docker logs mergesonic --since 48h (3 lines); ss on 3015 (empty); commit 2d32718; post-teardown docker compose ps (6 running); curl 3016 ping status=ok; curl 3015 connection refused]
    files: [music/compose.yaml]
  - id: t2
    text: mergesonic source was VPS-only (never committed); main.go (413 lines) + go.mod + Dockerfile archived under docs/wiki/raw/mergesonic/ before deletion — it remains the reference for the ext-deezer-/ext-youtubemusic- id namespacing approach (wiki fugue-fork-investigation c17).
    status: verified
    support: 1
    evidence: [git log --all -- music/mergesonic → empty; docs/wiki/raw/mergesonic/main.go committed in 2d32718]
    reviewed: 2026-12-29
  - id: t3
    text: "The /opt/stacks/music/typescript entry flagged 'purpose unknown' in the handoff was a typescript(1) session transcript from the 2026-12-27 navidrome user-creation debug session, containing a password echo — sensitive residue, deleted from the VPS as part of teardown."
    status: verified
    support: 1
    evidence: ["cat /opt/stacks/music/typescript: 'Script started on 2026-12-27 ... user create ... password ... Script done'"]
---


# Mergesonic teardown

Removed: compose service block, VPS source dir, stray transcript file.
Preserved: archived source under `docs/wiki/raw/mergesonic/` (id-namespacing
reference for the fugue-fork investigation page).

Post-teardown music stack (verified running): navidrome, fiesta-dz,
fiesta-yt, fugue (v0.2.0-music.6), music-cleanup, listen-together.

See also: `music/fugue-fork-investigation.md` (c17 — mergesonic as prior-art
reference), `music/decision-opensubsonic-only-client-surface.md` (why fugue
won).
