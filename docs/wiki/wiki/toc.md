# Wiki TOC

> 23 pages across 3 topics. Per-topic tables: `toc/<topic>.md`. Full machine index: `index.md`.

| Topic | Pages | Table |
|-------|-------|-------|
| gotchas | 9 | [toc/gotchas.md](toc/gotchas.md) |
| music | 12 | [toc/music.md](toc/music.md) |
| patterns | 2 | [toc/patterns.md](toc/patterns.md) |

## Recently updated
- [ink-music Find ranks the synced library copy, not a live server search](gotchas/ink-find-searches-synced-library-not-live-search.md) — ink's Find page never sends live search3 to the server; it ranks the on-phone copy built by empty-query search3 + getAlbumList2 at sync. Server-side enumeration gaps therefore cap what ink can find. (2026-12-31)
- [octo-fiesta-image: A/B builds at historical refs + rebasing patches onto upstream drift](patterns/octo-fiesta-image-ab-builds-and-patch-rebasing.md) — How to build a historical octo-fiesta patch set for A/B testing (workflow_dispatch ref + upstream_ref, fork-<sha> tag only) and how to rebase a patch when upstream drift breaks the daily build. Digest-record step always 403s — read digests from build logs. (2026-12-31)
- [fiesta RG tags: FLAC must be Xiph (VORBIS_COMMENT), not ID3v2 TXXX — taglib writes where nobody reads](gotchas/fiesta-rg-tags-utf16-id3-in-flac.md) — RESOLVED 2026-12-30 — FLAC RG originally landed as ID3v2 TXXX UTF-16 frames nobody reads inside a FLAC (navidrome empty replayGain, ExoPlayer emits no ID3 metadata for FLAC); tagger now writes Xiph comments. Old UTF-16-TXXX files still exist on disk and read as UNTAGGED. (2026-12-30)
- [Fugue cache refresh 401s on passthrough backends (by design)](gotchas/fugue-cache-refresh-401-passthrough.md) — fugue's internal cache refresh cannot authenticate to passthrough fiesta backends (source=Internal → no relayable creds → 401); pre-existing since v0.2.5-R1 start. Stale cache answers repeated queries. (2026-12-30)
- [Fugue refresh 401 blocks the navidrome overlay](gotchas/fugue-refresh-401-blocks-overlay.md) — Passthrough cache-refresh 401 was benign until the overlay made fiesta catalog caching load-bearing; fix is refresh_auth() with env admin creds. (2026-12-30)
