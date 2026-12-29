# gotchas

| Page | Type | Tags | Summary | Updated |
|------|------|------|---------|---------|
| [gotchas/deploy-image-tags-and-registry.md](../gotchas/deploy-image-tags-and-registry.md) | concept |  | (no summary) | 2026-12-29 |
| [gotchas/gotcha-subsonic-token-auth-feishin-sends.md](../gotchas/gotcha-subsonic-token-auth-feishin-sends.md) | concept |  | (no summary) | 2026-12-29 |
| [Ranking simulations need the real OSA Damerau, not difflib](../gotchas/ranking-simulations-need-real-osa.md) | gotcha | fugue ranking simulation gotcha | Offline ranking simulations must replicate relevance.rs's OSA Damerau exactly; difflib.SequenceMatcher gave good↔code = 0.75 vs the real 0.25 and sent the artist-floor diagnosis down a wrong path. | 2026-12-30 |
| [TagLib M4A reads must go through GetTag(TagTypes.Apple)](../gotchas/taglib-m4a-combinedtag-not-appletag.md) | gotcha | taglib csharp m4a replaygain | file.Tag on an M4A is a CombinedTag; casting it to AppleTag returns null and tag reads silently return nothing. | 2026-12-29 |
