---
title: LDAP pivot path comparison — A (joestump fork) vs B (OIDC plugin + Authelia)
type: decision-support
topic: music
tags: [navidrome, lldap, authelia, comparison, phase5]
updated: 2026-12-29
summary: "Side-by-side of the two viable paths for authenticating navidrome against lldap. SUPERSEDED 2026-12-29 (evening): path A was selected, then DECLINED after the fork's auth model was read from source — LDAP-backed users lose Subsonic token + p= auth (fork clears their stored password by design), so the 3-user stack gains little vs the fork-maintenance cost. D1 final = status quo (local users); revisit only if password rotation becomes a real pain."
sources: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md]
claims:
  - id: x1
    text: "Service identities (fiestas admin creds, music-cleanup env, fugue-internal) stay LOCAL navidrome users in both paths — D2 taken 2026-12-29; LDAP is for human logins only."
    status: user-stated
    support: 1
    evidence: ["user answer 2026-12-29: 'Keep local users (Recommended)'"]
    reviewed: 2026-12-29
---


# Path comparison

> **DECISION HISTORY (D1, 2026-12-29):** Path A selected in the morning, then
> **DECLINED in the evening** after reading the fork's auth code
> (server/subsonic/middlewares.go L275-295): LDAP-backed users have an EMPTY
> stored password (cleared on every login), so Subsonic token auth AND p=
> plaintext FAIL for them by design — every human client would need a
> per-player API key pasted per device. With only 3 human users, that
> migration cost + permanent fork dependency (single maintainer, AI-assisted,
> 3.5wk-old rebase) outweighs the benefit of directory-driven logins.
> **D1 final = status quo** (navidrome stays on upstream 0.66.0 with local
> users). Path B (OIDC plugin + Authelia) also declined: nothing breaks, but
> a permanent SSO stack for 3 users is not worth it. The plan file
> docs/plans/2026-12-29-navidrome-ldap-pivot.md is shelved unexecuted. Fugue's
> auth work (relay, sessions) survives untouched — it validates whatever
> navidrome accepts. Revisit trigger: password rotation becomes a real pain,
> or the user count grows materially.

## What's fixed in both

- **No navidrome upgrade needed.** API-key auth is already in v0.66.0; the fork
  line also carries it (merge-base verified `4cdffd56` ancestor).
- **Subsonic clients work in both** via per-player API keys
  (Settings → Players & API keys): `apiKey` param for clients that support it,
  `nds_`-prefixed password fallback for Feishin.
- **Service identities stay local users** (D2) — fiestas, music-cleanup,
  fugue-internal unchanged; zero migration.
- **LLDAP remains the identity source** (D0 goal); per-app group redesign deferred.
- **Rollback** in both = restore the upstream image / remove the plugin; local
  users never disappear.

| Axis | **A — joestump/navidrome-ldap** | **B — upstream + oidc-plugin + Authelia** |
|---|---|---|
| Image | `ghcr.io/joestump/navidrome-ldap` (fork delta = LDAP auth only, rebased Dec 5 onto upstream line incl. API keys) | official `navidrome/navidrome` (what we run now) |
| Human login UX | Password form, validated against lldap directly — native feel, every client that supports password login | "Sign in with Authelia" button on navidrome web login; Subsonic apps unaffected (API keys) |
| New component | none (image swap) | **Authelia** must be deployed and stay healthy (exists as archived branch + `authelia_default` network, but currently not running) |
| Identity flow | navidrome → lldap bind (ND_LDAP_HOST/BINDDN/BASE/SEARCHFILTER; ADMINGROUP → admin recomputed every login) | browser → Authelia (OIDC RP) → lldap behind it |
| Provisioning | auto-create on first login (auth_type='ldap'); adminship follows lldap group — source of truth in directory | auto-create on first plugin login (Create new users + AutoCreateUsers); adminship stays navidrome-local (manual) |
| Admin story | directory-driven (add to lldap group = admin; demote warning: existing admin must be in group BEFORE enabling; demotion doesn't revoke user_library rows) | manual per user in navidrome UI |
| User password edits | locked from editing (LDAP is truth) — password rotation in lldap just works | locked for plugin-created users; existing local users keep passwords |
| Maintenance risk | **fork**: single maintainer, AI-assisted, last commit 2026-12-05 (~3.5 wk), LLDAP-tested by author; upstream drift = rebase lag | **plugin**: official but "maintainer wanted" (unmaintained); Authelia itself is actively maintained (independent project) |
| Failure modes | lldap down → login fails (Subsonic via API keys keeps working) | Authelia down → web login fails (Subsonic via API keys keeps working); one more service to monitor |
| Config surface | 8 ND_LDAP_* env vars in compose; tested LLDAP semantics | OIDC plugin config in navidrome UI (issuer/clientId/callback), full Authelia config (OIDC provider, lldap backend, session), plus plugin permission gates |
| Dark-path risk | mixed local+LDAP users behavior not yet sandbox-verified | link-existing-users takeover caveat; plugin unmaintained may lag navidrome API |
| Reversibility | image tag swap back | remove plugin + optionally tear down Authelia |
| Effort | small: compose env + digest pin + missael pre-added to admin group + verify | medium: Authelia deployment (config, secrets, TLS), plugin install/config, callback route |

## Net read

- **A** is fewer moving parts and puts adminship in the directory (matches your
  `lldap_apps_admin` design instinct) — the cost is trusting a fork.
- **B** keeps navidrome stock (zero fork risk) but pays with a permanent
  Authelia service and an unmaintained plugin, and adminship stays manual.

Either path keeps Subsonic working via API keys and keeps service identities local.
