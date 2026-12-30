---
title: "fiesta RG tags: FLAC must be Xiph (VORBIS_COMMENT), not ID3v2 TXXX — taglib writes where nobody reads"
type: gotcha
topic: gotchas
summary: RESOLVED 2026-12-30 — FLAC RG originally landed as ID3v2 TXXX UTF-16 frames nobody reads inside a FLAC (navidrome empty replayGain, ExoPlayer emits no ID3 metadata for FLAC); tagger now writes Xiph comments. Old UTF-16-TXXX files still exist on disk and read as UNTAGGED.
tags: [octo-fiesta, replaygain, flac, taglib, testing]
updated: 2026-12-30
claims:
  - id: flac-xiph-fix
    status: verified
    support: live-probe
    evidence:
      - kind: commit
        ref: "octo-fiesta@789014d"
      - kind: file
        ref: ../octo-fiesta/octo-fiesta/Services/Common/ReplayGainTagger.cs
      - kind: command
        ref: "Skillet - Falling Inside the Black: file starts 'fLaC' (no ID3), Xiph REPLAYGAIN_TRACK_GAIN ASCII-present (-11.4 dB), navidrome search3 replayGain {trackGain: -11.4, trackPeak: 1.28825}"
  - id: user-confirmed-ink
    status: user-stated
    support: user-confirmation
    evidence:
      - kind: user
        ref: "m02813: 'comatose, the example, does have rg in ink music, i think we found the issue'"
---

## Root cause (2026-12-30, fixed)

fiesta's `ReplayGainTagger` (ffmpeg ebur128 + TagLib) hooked in the shared download save
path tags every backend's downloads — no per-provider patch needed. But its default branch
preferred `GetTag(Id3v2, create: true)` over Xiph, so FLAC tags landed as **ID3v2 TXXX
UTF-16 frames inside an ID3 header prepended to the FLAC** — a place nothing reads:

- navidrome (taglib) reported `replayGain: {}` for such files
- ExoPlayer's FLAC extractor emits `VorbisComment` metadata only — the ID3 block is
  invisible to ink
- `ffprobe` shows only Xiph tags for FLAC

**Fix** (octo-fiesta commit `789014d`, image `478abe5fe0b3`): `TagFile` matches
`TagLib.Flac.File` first and writes `REPLAYGAIN_TRACK_GAIN`/`_PEAK` into the Xiph
VORBIS_COMMENT — what metaflac, navidrome, and ExoPlayer all read. New FLAC downloads
start with `fLaC` (no ID3 header) and are readable everywhere. **User-confirmed audible
RG in ink** on a post-fix download (m02813).

## Residual trap

Files downloaded before the fix carry the dead UTF-16 TXXX form. ASCII grep still
false-negatives on them (`grep -a "R.E.P.L.A.Y"` or Python
`"REPLAYGAIN".encode("utf-16-le") in data` to check). To migrate an old file:
delete + re-stream it (redownload retags) — no in-place re-tagger exists.

## Where clients read RG

- **ink**: from the playing stream's own tags (`VorbisComment` for FLAC/Ogg, `TXXX`
  for MP3, Mp4Gain hand-parser for local M4A), falling back to the `replayGain` object
  in song JSON (navidrome serves it; the fugue overlay merges it onto fiesta ids).
