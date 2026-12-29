# Plan: navidrome LDAP pivot (path A — joestump fork)

Companion to the compass design in the LDAP pivot investigation wiki pages.
All pre-flight facts verified by probes (see
`docs/wiki/raw/music/2026-12-29-lldap-ground-truth-probes.md`).

## Prereqs / verified state

- lldap reachable at `ldap://127.0.0.1:3890` (host), base
  `dc=deadkper,dc=com`; admin bind works with `.env` LLDAP_ADMIN_PASSWORD.
- missael already in `lldap_admin` (fork ADMINGROUP precondition satisfied).
- svc-apps env-vs-DB password drift found (bind error 49) — pre-flight fix
  required because the fork will bind as svc-apps.
- Fork line carries upstream API-key auth (merge-base 4cdffd56 ancestor);
  latest image digest `sha256:4b9aba07f80bd83826f7fa8fda7893da10ecb519751a999c513a0afca57df36f`.
- Service identities stay LOCAL users (D2): fiestas admin creds,
  music-cleanup env, fugue-internal — untouched.
- Rollback = swap image back to `navidrome/navidrome:0.66.0` + remove env.

## Steps

### Phase 0 — pre-flight fix (svc-apps bind)

1. Reconcile svc-apps password: read the working bind password from
   Jellyfin's LDAP-Auth.xml secret (ground truth), update
   `LLDAP_SERVICE_ACCOUNT_PASSWORD` in `/opt/stacks/.env` to match, verify
   `ldapsearch -D uid=svc-apps,...` binds OK. If the DB value is unrecoverable
   from configs, use lldap's admin API to set svc-apps' password to the env
   value (bootstrap.py `_sync_admin_password` pattern).

### Phase 1 — compose change (local commit, push, VPS reset — standard flow)

1. `lldap/compose.yaml`: publish LDAP on the tailnet IP as well — OR attach
   navidrome to `lldap_default`. **Decision: attach networks.**
   - In `music/compose.yaml`: navidrome service gains
     `networks: [music-internal, lldap_default]`; bottom `networks:` gains
     `lldap_default: {name: lldap_default, external: true}`.
   - lldap stays loopback-only (no new exposure).
2. `music/compose.yaml` navidrome service:
   - image: `ghcr.io/joestump/navidrome-ldap:latest` + explicit digest pin
     comment (`sha256:4b9aba07...`; compose digest syntax
     `image: repo@sha256:...` — pick one, keep tag for readability via
     `image: ghcr.io/joestump/navidrome-ldap:latest@sha256:...`).
   - env (values from `/opt/stacks/.env`, new keys):
     - `ND_LDAP_HOST=ldap://lldap:3890`
     - `ND_LDAP_BINDDN=uid=svc-apps,ou=people,dc=deadkper,dc=com`
     - `ND_LDAP_BINDPASSWORD=${LLDAP_SERVICE_ACCOUNT_PASSWORD}`
     - `ND_LDAP_BASE=dc=deadkper,dc=com`
     - `ND_LDAP_SEARCHFILTER=(uid=%s)`
     - `ND_LDAP_NAME=cn` · `ND_LDAP_MAIL=mail`
     - `ND_LDAP_ADMINGROUP=cn=lldap_admin,ou=groups,dc=deadkper,dc=com`
   - No ND_LDAP_ADMINFILTER (lldap exposes memberOf; ADMINGROUP suffices).
3. Commit locally on `music-jam-stack`, push, VPS `git fetch && git reset
   --hard origin/music-jam-stack`.

### Phase 2 — deploy + verify

1. Backup navidrome data dir (`/srv/navidrome-data`) to
   `/srv/navidrome-data.pre-ldap-$(date)` (cheap, reversible safeguard;
   fork migrates auth_type on login and clears stored LDAP-user passwords —
   one-way per user).
2. `docker compose up -d navidrome` (force-recreate). Watch logs for LDAP
   init errors (invalid ADMINFILTER etc. fail fast at startup).
3. Verify matrix (agent probes):
   - Local service users still auth: fiestas admin ping via navidrome
     `/rest/ping` u/t/s (their creds are local, unaffected).
   - music-cleanup pass green (its env creds are local).
   - fugue-internal ping ok; fugue relay validation still ok (it validates
     whatever navidrome accepts — local path unchanged).
   - Container→lldap: `docker exec navidrome wget -qO- lldap:3890` (or use
     navidrome logs after a login attempt) proves network attach.
   - Web UI login as missael with the **lldap** password (LLDAP_ADMIN_PASSWORD)
     → 200 + JWT. This is the user's confirmation step for web login.
4. **User confirmation (REQUIRED)**: from THEIR Feishin client, OpenSubsonic
   entry on 3016:
   - first: plain login as missael with the lldap password (relay → navidrome
     → LDAP; LDAP-backed users may need an API key for Subsonic — fork
     README says Subsonic clients authenticate with per-player API keys
     once auth_type='ldap' is set. If the plain password path fails,
     create an API key in navidrome web UI (Players & API keys) and paste
     it into Feishin in place of the password — nds_ fallback makes it work
     as `p=`).
   - then: search returns results (fugue fan-out, 3 backends).
   User-visible sign-off = the only acceptance proof, per standing rules.

### Phase 3 — follow-ups (separate small commits)

1. music/README.md refresh (fugue is the client surface; drop fiesta-direct
   URLs; note LDAP login).
2. Update handoff step 5 status + wiki (fugue-fork-investigation page
    follow-ups, LDAP pivot decision page → executed).
3. Optional hygiene: fix music/README deploy note (`/srv/env/music.env` is
    stale — actual env is `/opt/stacks/.env`).

## Rollback (any failure)

- `image:` back to `navidrome/navidrome:0.66.0`, remove ND_LDAP_* env +
  lldap_default network from the navidrome service, `up -d --force-recreate`.
- Data: restore `/srv/navidrome-data` backup if the fork's migration touched
  user rows. Local users' passwords were never stored for LDAP-backed users
  only; local users are untouched by design (D2).

## Open risks (accepted / to watch)

- Fork maintenance: single maintainer, AI-assisted; digest pinned; rollback
  trivial.
- Mixed mode (local service users + LDAP humans) is the fork's supported
  default per README (auth_type per user), but our Phase 2 verification
  matrix proves it on OUR stack.
- lldap outage → web login fails; Subsonic (API keys + local users) keeps
  working — acceptable per design.
