# Homelab stacks (UpCloud San Jose, Debian 12/13 + Docker + Dockge)

Copy each folder into `/opt/stacks/`. Deploy from Dockge UI or `docker compose up -d` per stack.

Shared conventions:
- All state lives under `/srv/<app>` on the host (easy Restic backup target).
- Nothing is exposed except via Cloudflare Tunnel (HTTP) or the ports listed below.
- `TZ=America/Mexico_City` — adjust if needed.

## Stacks

### dockge
The panel itself. UI on 127.0.0.1:5001, exposed only via Cloudflare Tunnel
(`dockge.deadkper.com` → `http://localhost:5001`, protect with an Access policy).
Manages the stacks in `/opt/stacks` directly — this repo IS its stacks dir.

### vaultwarden
Password vault. HTTP via Cloudflare Tunnel, port 8220 not exposed publicly.
ADMIN_TOKEN: generate with `docker exec -it vaultwarden /vaultwarden hash` (argon2), set in `.env` (copy `.env.example` at repo root and fill it in).

### lstu
URL shortener (itinsight/Lstu image maintained by lucatac? — official: `ypicle/lstu` not certain; uses `lstu/lstu`). listens on 3001, reverse-proxied via Cloudflare Tunnel.

### nextcloud
All-in-one (`nextcloud/all-in-one`) — official supported image, includes DB/redis/collabora.
Needs ports 80/443 free locally for its internal Apache; in this layout we run it
behind the AIO reverse proxy with Cloudflare Tunnel pointing at `https://localhost:8443`.
AIO requires you set NEXTCLOUD_DATADIR=/srv/nextcloud/data in its setup UI.
Simpler alternative if AIO fights the tunnel: plain `nextcloud/apache` + mariadb stack (say the word).

### tailscale
VPN + MagicDNS; no inbound ports at all (outbound-only to Tailscale coordination).
One-time: create an auth key (login.tailscale.com/admin/settings/keys), put it in
.env as TS_AUTHKEY, `docker compose up -d`. Friends: install Tailscale, accept the
tailnet invite. Jellyfin reachable at http://homelab:8096 via MagicDNS.
Advertised as exit node for hostile networks.

### jellyfin  (replaces "plex or something similar")
Media server for streaming your movies/photos over the VPN. Internal only; access via
Tailscale at http://homelab:8096 . Add storage volumes when you know where media lives
(an UpCloud Volume mounted at /srv/media is the lazy path).

## Backups (restic, host-level, not a stack)

Install: `apt install restic` + `rclone`. Nightly:
  restic -r rclone:b2:deadkper-backups backup /srv --exclude=*.lock
Keep a second copy on an UpCloud Object Storage bucket. Vaultwarden DB: use
`sqlite3 .backup` (see vaultwarden stack's backup hook) — never cp a live DB.

## Updates
Watchtower stack included, monitor-only for vaultwarden, auto for the rest.
