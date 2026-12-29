# lldap ground-truth probes (2026-12-29, LDAP pivot pre-flight)

Live probes on the VPS, all re-runnable. Captured for the LDAP pivot design
(fugue-fork-investigation step 5 / path A = joestump/navidrome-ldap fork).

## lldap DB ground truth (ldapsearch, admin bind)

- BASE_DN = `dc=deadkper,dc=com`
- Working bind: `uid=admin,ou=people,dc=deadkper,dc=com` with the
  `LLDAP_LDAP_USER_PASS` value (= `.env` LLDAP_ADMIN_PASSWORD, 24 chars),
  confirmed both via `ldapsearch` on `ldap://127.0.0.1:3890` and via
  `POST http://127.0.0.1:17170/auth/simple/login` (JWT returned).
- **NOT working binds (probe-evidence, don't repeat):**
  - `uid=svc-apps` with `.env` LLDAP_SERVICE_ACCOUNT_PASSWORD → error 49
    (env-vs-DB drift for the service account; bootstrap.py has a
    `_sync_admin_password`-style reconcile pattern for exactly this class)
  - `uid=admin` with `.env` ADMIN_PASSWORD (34 chars) → error 49 (that's the
    navidrome password, not the lldap one — easy to confuse; also a probe
    lesson)
- Anonymous bind refused (error 48).
- Users: `admin`, `missael`, `letedss`, `svc-apps`.
- **missael membership: `lldap_admin`, `lldap_apps_admin`, `lldap_apps`,
  `lldap_password_manager`** — the fork's ADMINGROUP precondition (existing
  admin in the group BEFORE enabling) is already satisfied.
- Groups: `lldap_admin`, `lldap_apps`, `lldap_apps_admin`,
  `lldap_password_manager`, `lldap_strict_readonly`.

## Network topology (docker inspect)

- lldap container: on `lldap_default` only; ports published **loopback-only**
  (127.0.0.1:3890, 127.0.0.1:17170).
- navidrome container: on `music-internal` only → cannot reach
  `127.0.0.1:3890` (that's the host) nor lldap_default.
- jellyfin: host-networked → reaches `127.0.0.1:3890` (existing pattern,
  see `jellyfin/LDAP-Auth.xml.j2`).
- Options for navidrome→lldap: (a) attach navidrome to `lldap_default` via
  compose and bind to `lldap:3890`; (b) publish lldap on the tailnet IP.
  (a) is the cleaner in-stack path.
