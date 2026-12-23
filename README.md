# Homelab stacks (netcup VPS, Debian 12/13 + Docker + Dockge)

## Usage
Copy each folder into `/opt/stacks/`. Run `init.sh` on a fresh server (installs
packages, symlinks `stacks` into /usr/local/bin, generates secrets, brings every
stack up). Day to day, from anywhere:

    stacks up [stack...] [--recreate]   # bring all or named stacks up
    stacks down [stack...]              # bring all or named stacks down, print status
    stacks --status                     # container status table

`up` requires `ENV_SETUP=true` in .env (one-time gate); generated secrets print
once. Equivalent manual invocation: `python3 /opt/stacks/stacks.py ...`.

Shared conventions:
- All state lives under `/srv/<app>` on the host (easy Restic backup target).
- Nothing is exposed except via Cloudflare Tunnel (HTTP) or the ports listed below.
- `TZ=America/Mexico_City` — adjust if needed.

## Stacks

### lldap
Central auth. LDAP :3890 and web UI :17170 reachable only via containers on
`lldap_default` network / Cloudflare Tunnel (`lldap.<TOP_LEVEL_DOMAIN>`). Bind DN:
`uid=admin,ou=people,${LLDAP_BASE_DN}` (`.env`: LLDAP_ADMIN_PASSWORD).
Note: `LLDAP_LDAP_USER_PASS` in .env is a retired name — nothing reads it.

### mail (stalwart)
Full mail server (SMTP 25/465/587, IMAP 143/993, UI 8080→127.0.0.1 only).
Mail domain from `.env` (TOP_LEVEL_DOMAIN), UI/webmail on `mail.<TOP_LEVEL_DOMAIN>` via Tunnel.
Directory: lldap (same host). STALWART_ADMIN_PASSWORD in .env for the
first-start wizard; afterwards config lives in /srv/stalwart/etc/config.toml.
DNS to publish after wizard: MX + SPF + DKIM + DMARC (wizard computes them).
Requires ufw allows for 25/465/587/143/993 and rDNS set in netcup SCP.

### dockge
The panel itself. UI on 127.0.0.1:5001, exposed only via Cloudflare Tunnel
(`dockge.<TOP_LEVEL_DOMAIN>` → `http://localhost:5001`, protect with an Access policy).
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

## exitnodes (five ProtonVPN exits: exit-mx1, exit-mx2, exit-ca1, exit-ca2, exit-ca3)

Reads stock Proton `.conf` files from the server's `/opt/wireguard/` (kept out of
this repo - they contain the Proton private key). Each gluetun mounts that dir
read-only and loads one conf; each tailscale sidecar shares the gluetun netns
and advertises an exit node. One reusable auth key (`TS_EXIT_AUTHKEY` in
/opt/stacks/.env) authorizes all five. Approve each in the Tailscale admin
(Machines -> route settings) before they appear in the phone's exit picker.

Original single-node `exitnode` stack (TS-CA-TO-88 via env vars) is superseded
by this stack; keep both running while validating, then `docker compose down`
the old one and retire `PROTON_WG_*` from `.env`.

Deploy on server:

```bash
mkdir -p /srv/tailscale/{exit-mx1,exit-mx2,exit-ca1,exit-ca2,exit-ca3}
cd /opt/stacks && git pull
cd exitnodes && docker compose up -d
```

### jellyfin  (replaces "plex or something similar")
Media server for streaming your movies/photos over the VPN. Internal only; access via
Tailscale at http://homelab:8096 . Add storage volumes when you know where media lives
(a provider Volume mounted at /srv/media is the lazy path).

## Backups (restic, host-level, not a stack)

Install: `apt install restic` + `rclone`. Nightly:
  restic -r rclone:b2:stacks-backups backup /srv --exclude=*.lock
Keep a second copy on object storage (rclone remote). Vaultwarden DB: use
`sqlite3 .backup` (see vaultwarden stack's backup hook) — never cp a live DB.

## Updates
Watchtower stack included, monitor-only for vaultwarden, auto for the rest.
