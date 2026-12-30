---
title: Open issues 2026-12-30 (RG-in-ink, empty browse, direct/ plan)
type: investigation
topic: music
summary: Open work after v0.2.5-R1 + single shared fiesta image — RG tags not applied by ink-music (4-hypothesis matrix), ink-music empty-library browse (enumeration gap, may self-resolve via navidrome once direct/ lands), yt direct/ plan parked, small leftovers.
tags: [ink-music, replaygain, enumeration, direct-path, open]
updated: 2026-12-30
claims:
  - id: c1
    status: provisional
    support: ["user report 2026-12-30: RG-tagged file streamed to ink-music, gain not applied", "~/Documents/Codes/personal/ink-music clone"]
    text: >-
      ink-music does not apply ReplayGain when streaming an RG-tagged file.
      Four-hypothesis matrix (discard in order): (1) file genuinely untagged
      — may have been downloaded during the RG-image-out testing window;
      verify with ffprobe on a FRESH download; (2) fiesta tag READ broken
      for FLAC (TagLibSharp combined/Xiph — M4A needed the same class of
      fix before); (3) replayGain field dropped by fugue merge; (4) payload
      shape mismatch — read ink-music's Kotlin RG parser before changing
      octo or fugue.
  - id: c2
    status: provisional
    support: ["ink-music Server.kt:193 empty-query search3 paging idiom", "2026-12-30 probe: fugue empty-query search3 → 0 (navidrome library empty); non-empty queries work"]
    text: >-
      ink-music builds its library via empty-query search3 paging; octo-fiesta
      upstream v0.12 cannot enumerate (getArtists/getAlbumList2/empty-query
      search3 all empty). BUT fugue fans search3 out to navidrome, which CAN
      enumerate — so once navidrome's musicfolder is non-empty (the planned
      yt direct/ mount + /srv/music/library), the empty-query idiom may
      return results through fugue without any octo patch. Probe before
      designing fugue-side synthesis or an octo enumeration patch.
raw: ../../raw/sessions/2026-12-30-session-2026-12-30-191427.md
---

# Open issues after v0.2.5-R1 (2026-12-30)

Detailed worklist lives in the session-local handoff (`handoff.md`,
gitignored). Wiki page records the two durable leads:

1. **RG-in-ink matrix** — 4 hypotheses, discard order fixed; fresh-download
   ffprobe first; read ink-music's parser before touching octo/fugue.
2. **Enumeration gap may self-resolve** — once navidrome's library is
   non-empty (direct/ plan), empty-query search3 through fugue likely
   returns real results; probe before building anything.

Statuses are provisional: neither claim has been probed end-to-end yet.

## Resolution 2026-12-30 (navidrome-overlay wave)

Both issues were resolved by the navidrome-catalog-overlay wave
(decisions: [navidrome-overlay-decisions](navidrome-overlay-decisions.md)):

- **Enumeration (c2): resolved.** Navidrome is the enumeration source;
  its mounts of streamed/deezer + streamed/yt are the catalog. Fugue's
  cache refresh was also fixed to sign passthrough backends with env admin
  creds ([gotcha](../gotchas/fugue-refresh-401-blocks-overlay.md)), so
  fiesta catalogs are cached and dedup forms cross-backend groups; the
  stream overlay serves dz/yt ids from navidrome twins. Verified live:
  3-backend dedup group + "stream overlay … -> navidrome twin" log.
- **RG-in-ink (c1): superseded.** With navidrome as playback source, the
  `replayGain` field is authoritative (getSong returns trackGain/trackPeak);
  the fiesta-side tagger stays as belt-and-braces. Ink-side audible check
  is the remaining user verification gate.
- Still open: yturl search-time indexing of url/id queries in ink (deferred;
  yturl patch resolves single url/id searches only).
