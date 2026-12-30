# gotchas

| Page | Type | Tags | Summary | Updated |
|------|------|------|---------|---------|
| [Fugue cache refresh 401s on passthrough backends (by design)](../gotchas/fugue-cache-refresh-401-passthrough.md) | gotcha | fugue octo-fiesta cache auth passthrough | fugue's internal cache refresh cannot authenticate to passthrough fiesta backends (source=Internal → no relayable creds → 401); pre-existing since v0.2.5-R1 start. Stale cache answers repeated queries. | 2026-12-30 |
| [Fugue star fanout with wrapped ext- ids no-ops](../gotchas/fugue-star-fanout-wrapped-ids-noop.md) | gotcha | fugue octo-fiesta star yt-direct ink-music | Starring through fugue with the wrapped base64 id returns ok but never downloads or stars; direct star on fiesta-yt with the plain ext- id works. ink-music pins need a fugue-side fix. | 2026-12-30 |
| [gotchas/deploy-image-tags-and-registry.md](../gotchas/deploy-image-tags-and-registry.md) | concept |  | (no summary) | 2026-12-29 |
| [gotchas/gotcha-subsonic-token-auth-feishin-sends.md](../gotchas/gotcha-subsonic-token-auth-feishin-sends.md) | concept |  | (no summary) | 2026-12-29 |
| [ink-music Find ranks the synced library copy, not a live server search](../gotchas/ink-find-searches-synced-library-not-live-search.md) | architecture | ink-music fugue search3 enumeration subsonic | ink's Find page never sends live search3 to the server; it ranks the on-phone copy built by empty-query search3 + getAlbumList2 at sync. Server-side enumeration gaps therefore cap what ink can find. | 2026-12-30 |
| [Ranking simulations need the real OSA Damerau, not difflib](../gotchas/ranking-simulations-need-real-osa.md) | gotcha | fugue ranking simulation gotcha | Offline ranking simulations must replicate relevance.rs's OSA Damerau exactly; difflib.SequenceMatcher gave good↔code = 0.75 vs the real 0.25 and sent the artist-floor diagnosis down a wrong path. | 2026-12-30 |
| [TagLib M4A reads must go through GetTag(TagTypes.Apple)](../gotchas/taglib-m4a-combinedtag-not-appletag.md) | gotcha | taglib csharp m4a replaygain | file.Tag on an M4A is a CombinedTag; casting it to AppleTag returns null and tag reads silently return nothing. | 2026-12-29 |
