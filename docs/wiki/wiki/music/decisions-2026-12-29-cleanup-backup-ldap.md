---
title: Music stack decisions 2026-12-29 — cleanup enabled, navidrome.db backup, LDAP declined
type: decision
topic: music
tags: [music, cleanup, backup, lldap, navidrome, phase5]
updated: 2026-12-29
summary: Three decisions executed/recorded — ephemeral cleanup switched on live (first pass deleted 4 stale candidates), navidrome.db daily backup service added, LDAP pivot declined (D1 = status quo).
sources: [../raw/music/2026-12-29-lldap-ground-truth-probes.md, ../../raw/sessions/2026-12-29-session-2026-12-29-204129.md]
files: [music/compose.yaml, music/cleanup/cleanup.py, music/backup/run.sh, handoff.md]
claims:
  - id: d1
    text: "Ephemeral cleanup is ENABLED (2026-12-29): CLEANUP_ENABLED=false lived in /opt/stacks/.env, overriding the compose default — both the compose default and the .env line had to change; after force-recreate the first live pass deleted 4 stale candidates (3 deezer flac + 1 yt m4a, older than the 6h grace, none favorited/in-playlist)."
    status: verified
    support: 1.0
    evidence: ["docker logs music-cleanup: 'pass: 4 candidate(s), enabled=True' + DEL lines", "grep /opt/stacks/.env:64 CLEANUP_ENABLED=false (pre-edit probe)"]
  - id: d2
    text: "Cleanup scope re-verified before enabling: cleanup.py deletes only /srv/music/streamed files (STREAMED_ROOT), keep-set = favorites + every playlist entry, .json/.lrc never deleted, imported/ and navidrome-data/ untouched."
    status: verified
    support: 1.0
    evidence: ["music/cleanup/cleanup.py L19-20, reap()"]
  - id: d3
    text: "navidrome.db backup: new music compose service navidrome-db-backup — alpine, sqlite .backup API (consistent copy), daily loop, dated snapshots /srv/backups/navidrome/, keep 14, data mounted read-only. User-scoped decision: DB only (users, stars, playlists, API keys are rows in the single navidrome.db); audio is recreatable from fiesta downloads / re-scan."
    status: user-stated
    support: 0.9
    evidence: ["first backup verified on VPS: 766KB navidrome.db + navidrome.db.20261229, backup log 'ok'"]
  - id: d4
    text: "LDAP pivot DECLINED (D1 final = status quo): the joestump fork clears stored passwords for LDAP-backed users on every login, so Subsonic token (u/t/s) AND p= auth fail for them by design — human clients would need per-device API keys. With 3 human users, that plus permanent fork dependency outweighs directory-driven logins. Path B (OIDC plugin + Authelia) also declined: nothing breaks, but a permanent SSO stack for 3 users is not worth it."
    status: user-stated
    support: 0.95
    evidence: ["fork source server/subsonic/middlewares.go L275-295 (/tmp/pi/navidrome-ldap clone)", "user decision 2026-12-29: 'keep using navidrome as is... seems like a lot of work for not much gain'"]
  - id: d5
    text: "Shelved artifacts: docs/plans/2026-12-29-navidrome-ldap-pivot.md (unexecuted), lldap per-app group redesign (bootstrap.py scaffolding exists: lldap_apps / lldap_apps_admin / lldap_strict_readonly). Revisit triggers: password rotation pain or user-count growth. svc-apps bind-password env-vs-DB drift (error 49) left alone — jellyfin/nextcloud binds currently work, do not touch unless one breaks."
    status: verified
    support: 0.9
    evidence: ["ldapsearch probe: uid=svc-apps bind with .env LLDAP_SERVICE_ACCOUNT_PASSWORD → error 49"]
