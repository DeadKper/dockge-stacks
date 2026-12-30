---
title: "fiesta RG tags: FLAC gets ID3v2 TXXX UTF-16, not Xiph — ASCII greps report false NOTAG"
type: gotcha
topic: gotchas
summary: fiesta's ReplayGainTagger writes FLAC tags as ID3v2 TXXX UTF-16 frames inside the file's existing ID3 header (Deezer files carry one), so checking tags with ASCII grep for REPLAYGAIN false-negatives; ink's ExoPlayer reads them fine.
tags: [octo-fiesta, replaygain, flac, taglib, testing]
updated: 2026-12-30
claims:
  - id: utf16-txxx
    status: verified
    support: VPS probe 2026-12-30
    evidence: >
      Fresh fiesta-dz download (Avicii - The Nights) logged "ReplayGain: -11.2 dB" yet ASCII
      `grep -c -i replaygain` returned 0; `grep -a "R.E.P.L.A.Y.G.A.I.N"` (NUL-dotted = UTF-16)
      matched. TagLib default branch (ReplayGainTagger.cs:117-121) prefers Id3v2 (create:true)
      over Xiph, and the Deezer flac ships with an ID3 header, so TXXX frames land there.
  - id: tagger-universal
    status: verified
    support: code read + live probe 2026-12-30
    evidence: >
      ReplayGainTagger.TagFile hooked at BaseDownloadService.cs L1083 inside
      SaveDownloadStreamToFileAsync — the shared save path for all providers, cache and
      permanent modes (commit 8cd0952, 2026-12-28). Verified: fresh dz download tagged;
      all 7 on-disk dz files tagged except one predating the tagger's image (refetched).
      yt-direct m4a files tagged (yt-dlp atoms overwritten/confirmed by same tagger).
files:
  - ../octo-fiesta/octo-fiesta/Services/Common/ReplayGainTagger.cs
  - ../octo-fiesta/octo-fiesta/Services/Common/BaseDownloadService.cs
---

## The traps

 fiesta's `ReplayGainTagger` (ffmpeg ebur128 + TagLib) is hooked in the shared download
 save path, so **every** backend's downloads are tagged — no per-provider patch needed.
 Two traps when verifying:

1. **FLAC files from Deezer carry an ID3v2 header**, and TagLib's default branch prefers
   Id3v2 (created if missing) over Xiph comments. The RG tags land as `TXXX` frames with
   UTF-16-encoded descriptions (`REPLAYGAIN_TRACK_GAIN`) inside that header.
2. **ASCII grep lies**: `grep replaygain` returns 0 on a correctly-tagged file. Check with
   `grep -a "R.E.P.L.A.Y"` (dots match the NUL bytes) or Python
   `"REPLAYGAIN".encode("utf-16-le") in data`.

## Where clients read RG

- **ink**: from the playing stream's own tags (ExoPlayer `TextInformationFrame` /
  `VorbisComment`) and from a `replayGain` object in song JSON — which navidrome serves
  for its own items but fiesta does not include in `getSong`.
- Old files downloaded before the tagger's image (pre 2026-12-29) have no tags; refetch
  (delete + re-stream) fixes them.
