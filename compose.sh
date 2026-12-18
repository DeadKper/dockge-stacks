#!/bin/bash
# One-shot bootstrap for /opt/stacks: env symlinks, data dirs, generated secrets,
# then bring every stack up. Safe to re-run: never overwrites existing files or
# secrets, never touches .env values that are already set.
set -euo pipefail

STACKS=/opt/stacks
ENV=$STACKS/.env
SRC=$STACKS/.env.example

[ -d "$STACKS/.git" ] || { echo "run on the server with /opt/stacks checked out" >&2; exit 1; }

# --- .env: create from example if missing, then fill only empty keys ---
if [ ! -f "$ENV" ]; then
  cp "$SRC" "$ENV"
  chmod 600 "$ENV"
fi

set_kv() { # key value — only writes if key missing or empty
  local k=$1 v=$2
  if grep -qE "^${k}=..*" "$ENV"; then return; fi
  sed -i "s|^${k}=.*|${k}=${v}|" "$ENV"
}

# WG_HOST: default to this host's public IPv4
WG_HOST_DEFAULT=$(curl -s4 https://ifconfig.me || true)
[ -n "${WG_HOST_DEFAULT:-}" ] && set_kv WG_HOST "$WG_HOST_DEFAULT"

# random secrets for keys left empty: WG_PASSWORD_HASH and ADMIN_TOKEN need
# argon2 hashes (generated below); cookie secrets get plain random strings.
gen_argon2() {
  local pw; pw=$(openssl rand -base64 24)
  printf 'password (store in your vault): %s\n' "$pw" >&2
  docker run --rm ghcr.io/wg-easy/wg-easy:latest wgpw "$pw" | sed 's/\$/\\$$/g'
}
if ! grep -qE '^WG_PASSWORD_HASH=..*' "$ENV"; then
  WG_PW=$(openssl rand -base64 24)
  HASH=$(docker run --rm ghcr.io/wg-easy/wg-easy:latest wgpw "$WG_PW" | awk -F= '{print $NF}')
  HASH=${HASH//\$/\$\$}
  set_kv WG_PASSWORD_HASH "$HASH"
  echo "wg-easy admin password: $WG_PW   (copy NOW, shown once)"
fi
if ! grep -qE '^ADMIN_TOKEN=..*' "$ENV"; then
  VW_PW=$(openssl rand -base64 24)
  HASH=$(docker run --rm vaultwarden/server:latest /vaultwarden hash "$VW_PW" 2>/dev/null | awk -F'[: ]+' '/ADMIN_TOKEN/{print $NF}')
  HASH=${HASH//\$/\$\$}
  set_kv ADMIN_TOKEN "$HASH"
  echo "vaultwarden admin password: $VW_PW   (copy NOW, shown once)"
fi

# --- env symlinks: stacks that read .env from their own dir ---
for d in wg-easy vaultwarden; do
  [ -e "$STACKS/$d/.env" ] || ln -s "$ENV" "$STACKS/$d/.env"
done

# --- lstu: real config from example (cookie secrets filled), writable data dir + db ---
if [ ! -f "$STACKS/lstu/lstu.conf" ]; then
  S1=$(openssl rand -hex 16); S2=$(openssl rand -hex 16)
  sed -e "s|@@SECRET1@@|$S1|" -e "s|@@SECRET2@@|$S2|" \
      "$STACKS/lstu/lstu.conf.example" > "$STACKS/lstu/lstu.conf"
  chmod 644 "$STACKS/lstu/lstu.conf"
fi

mkdir -p /srv/lstu/data
chown 1000:1000 /srv/lstu/data 2>/dev/null || chmod 777 /srv/lstu/data
touch /srv/lstu/data/lstu.db
chmod 666 /srv/lstu/data/lstu.db

# --- generic /srv prep for the rest ---
for d in jellyfin watchtower nextcloud; do mkdir -p "/srv/$d"; done
chmod 1777 /srv/media 2>/dev/null || { mkdir -p /srv/media && chmod 1777 /srv/media; }

# --- up every stack ---
for d in "$STACKS"/*/; do
  [ -f "$d/compose.yaml" ] || continue
  echo "=== $d"
  (cd "$d" && docker compose up -d --remove-orphans) || echo "WARN: $d failed"
done

docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
