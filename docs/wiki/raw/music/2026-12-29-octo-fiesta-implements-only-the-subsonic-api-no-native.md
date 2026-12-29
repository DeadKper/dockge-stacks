---
title: "octo-fiesta implements only the Subsonic API — no native navidrome /api/* routes"
type: raw-source
source: "https://github.com/V1ck3s/octo-fiesta/wiki/API-Endpoints"
collected: 2026-12-29
sha256: 5f43a36725910c9798c596d6012fb37c9108da857def60c1fbe9444acd4d5da6
---

octo-fiesta API Endpoints (wiki): "octo-fiesta implements the Subsonic API and adds transparent streaming provider integration... octo-fiesta acts as a proxy between your Subsonic client and Navidrome server. Most API calls are passed through unchanged, but several endpoints are enhanced to merge results from streaming providers." Enhanced endpoints are all /rest/* Subsonic paths (getAlbum, stream, search etc.); there is no mention of navidrome's native /api/* JSON routes (api/album, api/song, api/artist, api/playlist, api/queue, api/tag). Supported providers: Deezer, Qobuz, Tidal, Yandex, Apple Music, YouTube Music. External IDs: ext-<provider>-<type>-<id>, usable in any Subsonic endpoint that accepts an ID.
