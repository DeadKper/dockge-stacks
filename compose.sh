#!/bin/bash
# One-shot bootstrap for /opt/stacks: env symlinks, data dirs, generated secrets,
# then bring every stack up. Safe to re-run: never overwrites existing files or
# secrets, never touches .env values that are already set.
#
# Usage:
#   ./compose.sh                    # up every stack
#   ./compose.sh <stack>            # up only one stack (e.g. ./compose.sh exitnodes)
#   ./compose.sh <stack> --recreate # down + up --force-recreate for that stack
#   ./compose.sh down [stack]       # down one stack, or all if none given
set -euo pipefail

STACKS=${STACKS:-/opt/stacks}
ENV=$STACKS/.env
SRC=$STACKS/.env.example

[ -d "$STACKS/.git" ] || { echo "run on the server with /opt/stacks checked out" >&2; exit 1; }

# --- .env: create from example if missing, then fill only empty keys ---
if [ ! -f "$ENV" ]; then
  cp "$SRC" "$ENV"
  chmod 600 "$ENV"
fi

set_kv() { # key value — only writes if key missing or empty; single-quoted value
  local k=$1 v=$2
  if grep -qE "^${k}=..*" "$ENV"; then return; fi
  sed -i "s|^${k}=.*|${k}='${v}'|" "$ENV"
}

# random secrets for keys left empty: VAULTWARDEN_ADMIN_TOKEN needs an argon2 hash.
# ponytail: /vaultwarden hash panics without a tty in docker; local argon2 binary is equivalent (same params)
if ! grep -qE '^VAULTWARDEN_ADMIN_TOKEN=..*' "$ENV"; then
  command -v argon2 >/dev/null || apt-get install -y -qq argon2 >/dev/null 2>&1 || sudo apt-get install -y -qq argon2 >/dev/null 2>&1
  VW_PW=$(openssl rand -base64 24)
  HASH=$(printf '%s' "$VW_PW" | argon2 "$(openssl rand -base64 16)" -e -id -k 65540 -t 3 -p 4)
  HASH=${HASH//\$/\$\$}
  set_kv VAULTWARDEN_ADMIN_TOKEN "$HASH"
  echo "vaultwarden admin password: $VW_PW   (copy NOW, shown once)"
fi

# lldap secrets: generated when empty (admin account is the LDAP bind identity)
if ! grep -qE '^LLDAP_JWT_SECRET=..*' "$ENV"; then
  set_kv LLDAP_JWT_SECRET "$(openssl rand -hex 32)"
fi
if ! grep -qE '^LLDAP_ADMIN_PASSWORD=..*' "$ENV"; then
  PW=$(openssl rand -base64 24)
  set_kv LLDAP_ADMIN_PASSWORD "$PW"
  echo "lldap admin (bind) password: $PW   (copy NOW, shown once)"
fi

# lldap group defaults: injected into .env as editable values (kept out of
# .env.example). set_kv fills them if the key is missing or empty.
grep -q '^LLDAP_APPS_ADMIN_GROUP=' "$ENV" || echo 'LLDAP_APPS_ADMIN_GROUP=' >> "$ENV"
grep -q '^LLDAP_SERVICE_ACCOUNT_GROUPS=' "$ENV" || echo 'LLDAP_SERVICE_ACCOUNT_GROUPS=' >> "$ENV"
set_kv LLDAP_APPS_ADMIN_GROUP "lldap_apps_admin"
set_kv LLDAP_SERVICE_ACCOUNT_GROUPS "lldap_strict_readonly"
grep -q '^LLDAP_BASE_DN=' "$ENV" || echo 'LLDAP_BASE_DN=' >> "$ENV"
# derive base DN from TOP_LEVEL_DOMAIN if empty: tld -> dc=tld,dc=tld
_dn=$(sed -n 's/^TOP_LEVEL_DOMAIN=//p' "$ENV")
[ -n "$_dn" ] && set_kv LLDAP_BASE_DN "dc=${_dn//./,dc=}"
set_kv JELLYFIN_LDAP_SEARCH_GROUP "lldap_apps"
grep -q '^JELLYFIN_LDAP_SEARCH_GROUP=' "$ENV" || echo 'JELLYFIN_LDAP_SEARCH_GROUP=' >> "$ENV"

# --- env symlinks: every stack gets the central .env visible from its own dir ---
for d in "$STACKS"/*/; do
  name=$(basename "$d")
  [ "$name" = ".git" ] && continue
  [ -e "$d/.env" ] || ln -s "$ENV" "$d/.env"
done

# --- lstu: real config from example (cookie secrets filled), writable data dir + db ---
if [ ! -f "$STACKS/lstu/lstu.conf" ]; then
  S1=$(openssl rand -hex 16); S2=$(openssl rand -hex 16)
  sed -e "s|@@SECRET1@@|$S1|" -e "s|@@SECRET2@@|$S2|" \
      "$STACKS/lstu/lstu.conf.example" > "$STACKS/lstu/lstu.conf"
  chmod 644 "$STACKS/lstu/lstu.conf"
fi

# /srv data prep moved below the ENV_SETUP gate

# --- up stacks (all, or the named one) ---
TARGET=""
RECREATE=""
DOWN=""
for arg in "$@"; do
  case "$arg" in
    down) DOWN=1 ;;
    --recreate) RECREATE=1 ;;
    -*) echo "usage: ./compose.sh [stack] [--recreate] | down [stack]" >&2; exit 1 ;;
    *) TARGET=$arg ;;
  esac
done
if [ -n "$RECREATE" ] && [ -n "$DOWN" ]; then
  echo "--recreate and down are exclusive" >&2; exit 1
fi
if [ -n "$RECREATE" ] && [ -z "$TARGET" ]; then
  echo "--recreate needs a stack name" >&2; exit 1
fi

up_stack() { # dir
  echo "=== $1"
  # generated stacks: rebuild their compose.yaml before composing (fails hard on
  # missing env/wireguard confs - that's the point)
  if [ -f "$1/gen.py" ]; then
    python3 "$1/gen.py" || { echo "gen.py failed for $1 - aborting" >&2; exit 1; }
  fi
  if [ -n "$RECREATE" ]; then
    if docker compose --project-directory "$1" ps -q 2>/dev/null | grep -q .; then
      docker compose --project-directory "$1" down
    fi
    (cd "$1" && docker compose up -d --force-recreate --remove-orphans) || echo "WARN: $1 failed"
  else
    (cd "$1" && docker compose up -d --remove-orphans) || echo "WARN: $1 failed"
  fi
}

if [ -n "$DOWN" ]; then
  if [ -n "$TARGET" ]; then
    docker compose --project-directory "$STACKS/$TARGET" down || true
  else
    for d in "$STACKS"/*/; do
      [ -f "$d/gen.py" ] || [ -f "$d/compose.yaml" ] || continue
      echo "=== down $(basename "$d")"
      docker compose --project-directory "$d" down || true
    done
  fi
  docker ps --format 'table {{.Names}}\t{{.Status}}'
  exit 0
fi

# gate: bringing stacks up requires a manual ENV_SETUP=true in .env (down above
# is exempt). Exact match, so 'ENV_SETUP=false' or commented lines don't pass.
if ! grep -qE '^ENV_SETUP=true$' "$ENV"; then
  echo "ENV_SETUP is not true — edit $ENV, set ENV_SETUP=true, re-run" >&2
  exit 1
fi

# load env values into the shell (set -u; templating below needs LLDAP_* etc.)
set -a
. "$ENV"
set +a

# --- /srv data prep (up-path only) ---
mkdir -p /srv/lstu/data
chown 1000:1000 /srv/lstu/data 2>/dev/null || chmod 777 /srv/lstu/data
touch /srv/lstu/data/lstu.db
chmod 666 /srv/lstu/data/lstu.db
for d in jellyfin watchtower nextcloud; do mkdir -p "/srv/$d"; done
chmod 1777 /srv/media 2>/dev/null || { mkdir -p /srv/media && chmod 1777 /srv/media; }

# --- jellyfin: LDAP plugin + config so LDAP login works without WebUI setup ---
JF=/srv/jellyfin/config
mkdir -p "$JF/plugins/configurations"
# plugin: install from upstream release if missing (WebUI catalog install is the
# documented fallback when the download fails; XML still templated below)
if ! ls "$JF/plugins/LDAP Authentication_"* >/dev/null 2>&1; then
  if curl -fsSL -o /tmp/ldap-auth.zip \
      https://github.com/jellyfin/jellyfin-plugin-ldapauth/releases/download/v24/ldap-authentication_24.0.0.0.zip; then
    command -v unzip >/dev/null || apt-get install -y -qq unzip >/dev/null 2>&1 || sudo apt-get install -y -qq unzip >/dev/null 2>&1
    mkdir -p "$JF/plugins/LDAP Authentication_24.0.0.0"
    unzip -oq /tmp/ldap-auth.zip -d "$JF/plugins/LDAP Authentication_24.0.0.0"
    rm -f /tmp/ldap-auth.zip
  else
    echo "WARN: LDAP plugin download failed - install via Jellyfin web UI (Catalog: LDAP-Auth)" >&2
  fi
fi
# config: template once; NEVER overwrite - live file holds runtime state
# (LinkedJellyfinUserId user mappings) that must survive re-runs
if [ ! -f "$JF/plugins/configurations/LDAP-Auth.xml" ]; then
  sed -e "s|@@BASE_DN@@|${LLDAP_BASE_DN}|" \
      -e "s|@@BIND_PW@@|${LLDAP_ADMIN_PASSWORD}|" \
      -e "s|@@ADMIN_GROUP@@|${LLDAP_APPS_ADMIN_GROUP}|" \
      -e "s|@@SEARCH_GROUP@@|${JELLYFIN_LDAP_SEARCH_GROUP}|" \
      "$STACKS/jellyfin/LDAP-Auth.xml.example" > "$JF/plugins/configurations/LDAP-Auth.xml"
  chown 2000:2000 "$JF/plugins/configurations/LDAP-Auth.xml" 2>/dev/null || true
  chmod 644 "$JF/plugins/configurations/LDAP-Auth.xml"
fi

if [ -n "$TARGET" ]; then
  # stack dirs must have a compose source: gen.py (generated) or compose.yaml (static)
  [ -f "$STACKS/$TARGET/gen.py" ] || [ -f "$STACKS/$TARGET/compose.yaml" ] || { echo "no such stack: $TARGET" >&2; exit 1; }
  up_stack "$STACKS/$TARGET"
else
  for d in "$STACKS"/*/; do
    [ -f "$d/gen.py" ] || [ -f "$d/compose.yaml" ] || continue
    up_stack "$d"
  done
fi

docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
