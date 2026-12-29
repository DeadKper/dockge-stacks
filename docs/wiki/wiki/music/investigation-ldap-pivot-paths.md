---
title: LDAP pivot investigation (2026-12-29)
type: architecture/decision-summary
status: declined 2026-12-29 — D1 final = status quo
topic: music
tags: [navidrome, lldap, authelia, oidc, phase5, music]
updated: 2026-12-29
summary: "Investigation for handoff step 5 — navidrome has no native LDAP; three real paths exist. RESOLVED 2026-12-29 evening: D1 = status quo (declined all paths; see comparison-ldap-path-A-vs-B.md decision history — fork's auth model breaks Subsonic token/p= for LDAP users by design)."
sources: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md]
claims:
  - id: l1
    text: "Navidrome has NO native LDAP support (issue #141 open since 2020; deluan's direction = pluggable auth plugins; #6245 is only a first step). The handoff's ND_LDAP_* env premise is wrong — no such env exists."
    status: verified
    support: 1
    evidence: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md, "navidrome clone @88db138 grep"]
  - id: l2
    text: "Deployed navidrome v0.66.0 HAS plugin SSO: the official OIDC Login plugin (requires >=0.66.0) supports Authelia, Authentik, Keycloak, Dex, Google. Install oidc-login.ndp into <navidrome-data>/plugins/; config under Plugins→OIDC Login; Login Permission gates (link existing users / create new users, off by default; created users never admin); navidrome options AutoCreateUsers (default true) and HidePasswordLogin apply."
    status: verified
    support: 0.95
    evidence: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md]
  - id: l3
    text: "OpenSubsonic API-key auth IS in our build (v0.65.0 shipped #6219/4cdffd56): per-player keys via Settings→Players & API keys; client sends apiKey param (error 43 if mixed with u/p/t/s) or as password with nds_ prefix fallback (only after normal password check fails, only if the key belongs to u). Feishin does NOT implement the apikey extension but the p= fallback works (deluan-confirmed)."
    status: verified
    support: 0.9
    evidence: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md, "#6219 release notes"]
  - id: l4
    text: "joestump/navidrome-ldap fork (rebase of PR #590, AI-maintained): LDAP web login; username+password locked from editing; Subsonic API does NOT work for LDAP users until they create an app password; LDAP password never stored; scheduled LDAP sync disables/removes users and promotes/demotes admins. Image ghcr.io/joestump/navidrome-ldap:develop."
    status: verified
    support: 0.85
    evidence: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md]
  - id: l5
    text: "USER GOAL (2026-12-29): use the same lldap as the rest of the stack; since fiestas auth against navidrome, navidrome+lldap makes the whole music chain work. Fallback = Authelia SSO if found supported. lldap group redesign DEFERRED. User count: more/unknown — design for provisioning."
    status: user-stated
    support: 1
    evidence: [../raw/sessions/2026-12-29-session-2026-12-29-173213.md]
  - id: l6
    text: "SERVICE-IDENTITY constraint (all paths): fiestas (Subsonic__AdminUsername/Password), music-cleanup (ADMIN env), fugue-internal user authenticate via Subsonic. Under the LDAP fork they need app passwords; under OIDC-plugin path they need API keys (nds_ p= fallback) or stay as local non-LDAP users. Mixed local+LDAP user behavior must be verified per path."
    status: verified
    support: 0.9
    evidence: [../raw/music/2026-12-29-ldap-pivot-no-native-ldap-paths-oidc-plugin-0-66-0-upstream.md]
  - id: l7
    text: "D0 decisions 2026-12-29 (D1 pending below): none taken on path yet."
    status: verified
    support: 0.8
    evidence: []
    reviewed: 2026-12-29
---


# LDAP pivot — investigation summary (handoff step 5)

The premise in the handoff ("ND_LDAP_* env family") does not exist — navidrome
has no native LDAP. Three real paths, all reachable from our current state:

| Path | Shape | Subsonic clients | Cost/Risk |
|---|---|---|---|
| **A. joestump LDAP fork** | fork image, LDAP web login + app passwords | app password required per user (per device) | fork drift, AI-maintained |
| **B. OIDC plugin + OIDC IdP** (Authelia/Authentik in front of lldap) | upstream, plugin ships "Sign in with X"; users auto-created | per-player API keys (`nds_` p= fallback) | one-time setup; IdP must exist |
| **C. ExtAuth header auth** | proxy in front of web UI | not covered by proxy — API keys again | plumbing; subsumed by B-ish |

Shared facts (verified, see raw capture):
- Deployed navidrome v0.66.0 already has the plugin Auth capability and API-key
  auth — **no navidrome upgrade needed**.
- feishin: no apikey extension, but `nds_` password fallback works.
- Service identities (fiestas admin creds, music-cleanup env, fugue-internal)
  all authenticate via Subsonic — plan their migration explicitly.
- lldap group redesign is deferred (user decision); bootstrap.py's
  password-incident rule remains load-bearing when it happens.

User goal: same lldap identity as the rest of the stack; fallback = Authelia.
User count unknown/likely more — provisioning is in scope.

**Path decision pending (D1)** — next step in the compass loop.

Maintenance-drift note (D0, 2026-12-29): both non-upstream auth artifacts are
single-maintainer — the official oidc-plugin is upstream-authored but unmaintained
("maintainer wanted" in its README), and the navidrome-ldap fork is AI-maintained.
Either path carries drift risk; prefer upstream-first (oidc-plugin) and pin image
digests if the fork is chosen.
