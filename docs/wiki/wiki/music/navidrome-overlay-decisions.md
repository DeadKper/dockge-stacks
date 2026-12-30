---
title: "Music stack: navidrome-overlay design decisions (D1–D6)"
type: decision
topic: music
summary: "D1 yt-direct reverted; D2 ro parent-bind pitfall; D3 env creds; D4 overlay never affects search; D5 RG tagger kept; D6 fiesta downloader-only."
tags: [music, decisions, fugue, navidrome, octo-fiesta]
updated: 2026-12-30
files:
  - music/compose.yaml
  - ../fugue/fugue.toml.example
claims:
  - id: overlay-decisions-d1-d6
    status: user-stated
    support: design-doc
    evidence:
      - kind: file
        ref: ".superpowers/sdd/2026-12-30-navidrome-catalog-overlay/progress.md"
      - kind: commit
        ref: "fugue@07aad90..36bf456"
      - kind: commit
        ref: "octo-fiesta@4bcc6a0"
---

Design decisions from the 2026-12-30 navidrome-catalog-overlay compass loop
(spec: `.superpowers/sdd/2026-12-30-navidrome-catalog-overlay`, spec file
`/tmp/pi/8fac1a39d299384be2e414be2c7ecd58/specs/2026-12-30-navidrome-catalog-overlay-design.md`):

- **D1 — yt-direct fully reverted** (octo-fiesta commit `4bcc6a0`): the yt-direct patch, its
  navidrome mount, the reaper skip, and the `direct/` directory are all gone.
- **D2 — navidrome mounts**: `streamed/deezer:/music/deezer:ro`, `streamed/yt:/music/yt:ro`.
  Pitfall: the parent `/music` bind must NOT be `:ro` — runc cannot create child mountpoints
  under a read-only bind.
- **D3 — fugue admin creds via env vars** (`NAVIDROME_ADMIN_USER`/`NAVIDROME_ADMIN_PASSWORD`,
  mapped from `.env` by compose), read at fugue startup. User ruling; supersedes an earlier
  toml-config idea.
- **D4 — navidrome is a playback overlay only**: it never affects search positioning; dedup
  scoring and ranking stay untouched.
- **D5 — ReplayGainTagger kept** (belt-and-braces); the navidrome `replayGain` field is
  authoritative for clients.
- **D6 — fiesta is downloader-only**: `StreamWhileDownloading=false` (verified default,
  SubsonicSettings.cs) — first play of an uncached song waits for download + scan + match (~5s).
