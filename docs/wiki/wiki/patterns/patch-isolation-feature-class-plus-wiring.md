---
title: "Patch isolation: feature class + small wiring (octo-fiesta patches)"
type: pattern
topic: patterns
summary: User convention for octo-fiesta patches — a new self-contained class/module carries the feature logic and upstream code gets only small wiring hooks, so debugging splits into wiring vs feature.
tags: [octo-fiesta, patches, testing, convention]
updated: 2026-12-30
claims:
  - id: patch-isolation
    status: user-stated
    support: session 2026-12-30 (yt-direct work)
    evidence: User directive 2026-12-30: "we need to make sure patches are independent of code, so we add a new class/module that handles the new logic and just add a small wiring on old logic"
    text: Patches must be independent of upstream code — a new class/module carries the feature logic and the old code gets only small wiring. Debugging then isolates to two parts: wiring and feature.
raw: ../../raw/sessions/2026-12-30-session-2026-12-30-223408.md
---

## The convention

User convention (2026-12-30), stated during the yt-direct work: **"we need to make sure
patches are independent of code, so we add a new class/module that handles the new logic
and just add a small wiring on old logic — this should make it easier to debug since we
already isolate it to 2 parts, wiring and feature."**

`replaygain.patch` already follows this shape (new `ReplayGainTagger.cs` + one call site
in `BaseDownloadService.cs`). The `yt-direct.patch` follows it too: new
`YtDirectStorage.cs` owns the pin/stream decision and `direct/` prefix resolution;
`BaseDownloadService` gets two one-line hooks.

Session evidence for why this matters (from the same session's first attempt):
a version of the yt-direct change that edited `IsCacheDownload` globally failed the
streaming test suite deterministically (15/21) while passing every test in isolation;
restructuring into feature-class + wiring with the decision scoped to the YouTubeMusic
provider made the full suite green (1146/1146, 3 consecutive runs).

## Test environment note

dotnet is not installed on the dev machine. The octo-fiesta suite runs via docker:

```bash
docker run --rm -v "$PWD":/src -w /src mcr.microsoft.com/dotnet/sdk:10.0 \
  dotnet test octo-fiesta.Tests
```

Full suite ~7 s after first restore.
