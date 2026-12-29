---
title: TagLib M4A reads must go through GetTag(TagTypes.Apple)
type: gotcha
topic: gotchas
summary: file.Tag on an M4A is a CombinedTag; casting it to AppleTag returns null and tag reads silently return nothing.
tags: [taglib, csharp, m4a, replaygain]
updated: 2026-12-29
claims:
  - id: c1
    status: user-stated
    support: verified
    evidence: commit "Fix RG tag reading: use GetTag(TagTypes.Apple), not file.Tag cast" (octo-fiesta-yturl repo)
files:
  - octo-fiesta/Services/Common/ReplayGainTagger.cs
---

For M4A files, `TagLib.File.Tag` exposes a `CombinedTag`, not an `AppleTag`.
A cast (`file.Tag as AppleTag`) returns `null`, so any tag read through that
cast silently returns nothing — no error, just missing data.

## Correct pattern

```csharp
using var file = TagLib.File.Create(filePath);
var apple = file.GetTag(TagLib.TagTypes.Apple) as TagLib.Mpeg4.AppleTag;
```

For writes the same rule holds: `GetTag(TagTypes.Apple, create: true)`, never
`new AppleTag(file.Tag)` (its constructor wants `IsoUserDataBox`, which the
combined tag is not).

## Cost of getting it wrong

One full deploy cycle of the fiesta ReplayGain enrichment shipped as a
no-op: the tagger had written the freeform atoms correctly (verified with
ffprobe), but the response-builder read went through the failed cast and
always returned `(null, null)`. Found only by adding debug logging around
the lookup. The write path in `ReplayGainTagger.TagFile` had already been
fixed the same way days earlier — the read path was written independently
and repeated the mistake.

## Source

- Raw session: `raw/sessions/2026-12-29-session-2026-12-29-204129.md`
