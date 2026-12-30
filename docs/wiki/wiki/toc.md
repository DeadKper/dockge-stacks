# Wiki TOC

> 21 pages across 3 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 9 | [toc/gotchas.md](toc/gotchas.md) |
| music | 11 | [toc/music.md](toc/music.md) |
| patterns | 1 | [toc/patterns.md](toc/patterns.md) |

## Recently updated
- [fiesta RG tags: FLAC gets ID3v2 TXXX UTF-16, not Xiph — ASCII greps report false NOTAG](gotchas/fiesta-rg-tags-utf16-id3-in-flac.md) — fiesta's ReplayGainTagger writes FLAC tags as ID3v2 TXXX UTF-16 frames inside the file's existing ID3 header (Deezer files carry one), so checking tags with ASCII grep for REPLAYGAIN false-negatives; ink's ExoPlayer reads them fine. (2026-12-30)
- [Fugue cache refresh 401s on passthrough backends (by design)](gotchas/fugue-cache-refresh-401-passthrough.md) — fugue's internal cache refresh cannot authenticate to passthrough fiesta backends (source=Internal → no relayable creds → 401); pre-existing since v0.2.5-R1 start. Stale cache answers repeated queries. (2026-12-30)
- [Fugue refresh 401 blocks the navidrome overlay](gotchas/fugue-refresh-401-blocks-overlay.md) — Passthrough cache-refresh 401 was benign until the overlay made fiesta catalog caching load-bearing; fix is refresh_auth() with env admin creds. (2026-12-30)
- [Fugue star fanout with wrapped ext- ids no-ops](gotchas/fugue-star-fanout-wrapped-ids-noop.md) — Starring through fugue with the wrapped base64 id returns ok but never downloads or stars; direct star on fiesta-yt with the plain ext- id works. ink-music pins need a fugue-side fix. (2026-12-30)
- [ink-music Find ranks the synced library copy, not a live server search](gotchas/ink-find-searches-synced-library-not-live-search.md) — ink's Find page never sends live search3 to the server; it ranks the on-phone copy built by empty-query search3 + getAlbumList2 at sync. Server-side enumeration gaps therefore cap what ink can find. (2026-12-30)
