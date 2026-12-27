# music

Navidrome + 2× octo-fiesta (deezer/yt-music) + cleanup + listen-together (jam).

- Symfonium/clients → `music.deadkper.com/stream/deezer` or `/stream/yt` (fiesta URLs, NOT navidrome directly)
- admin UI → navidrome (loopback + cloudflared catch-all)
- cleanup.py: deletes streamed/ files not favorited/in-playlist older than GRACE_HOURS
- jam: Feishin client → ws music.deadkper.com/jam (no web UI; browser deferred)

Deploy: stacks.py bootstrap music (env from /srv/env/music.env)
