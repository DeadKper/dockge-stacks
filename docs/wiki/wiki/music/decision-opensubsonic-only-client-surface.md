---
title: OpenSubsonic is fugue's complete client surface; /api dropped
type: decision
topic: music
tags: [fugue, feishin, opensubsonic, phase3b, decision]
updated: 2026-12-29
summary: User decision 2026-12-29 — fugue stays Subsonic-API-only; the OpenSubsonic client entry is the primary and complete surface; Phase 3b native /api browse dropped; /auth/login retained for the session-token fallback.
sources: [../raw/sessions/2026-12-29-session-2026-12-29-173213.md]
claims:
  - id: d1
    text: "Phase 3b (native /api/* browse) is DROPPED by user decision. The OpenSubsonic entry (server-type OpenSubsonic, legacyAuth off) is the primary client surface and has always been the complete one — it gave login + playback pre-fork (handoff step 6) and is strictly better with the fork (token relay + 3-backend search fanout). Fugue remains Subsonic-API-only."
    status: user-stated
    support: 1.0
    evidence: ["user message 2026-12-29: 'we can keep fugue at opensubsonic imo... do we pivot this plan point?' + follow-up 'yes, i think we need to check phase 2' (approval)"]
  - id: d2
    text: "/auth/login stays shipped even with /api dropped: it hosts the session machinery that resolve_session_creds (commit 7904bf3) uses — the fix that made Feishin's Subsonic-path search fan out to all backends. Not wasted work."
    status: verified
    support: 0.9
    evidence: ["src/subsonic/auth.rs AuthenticatedUser::from_request_parts session-token branch", "src/subsonic/session.rs resolve_session_creds"]
    files: ["../../../fugue/src/subsonic/auth.rs", "../../../fugue/src/subsonic/session.rs"]
  - id: d3
    text: "Accepted casualty: the Navidrome-type Feishin entry's home carousels/playlist views hit /api/album, /api/playlist, /api/tag which 404 by design. Harmless warnings; users should use the OpenSubsonic entry."
    status: verified
    support: 0.9
    evidence: ["docker logs fugue: 'unhandled endpoint: /api/album' warnings with no functional impact on OpenSubsonic entry"]
  - id: d4
    text: "Future Jellyfin integration = a new fugue backend (fugue learns Jellyfin's backend API, reshapes to Subsonic responses). Client surface unaffected — no Feishin change needed."
    status: user-stated
    support: 0.9
    evidence: ["user agreement in the 2026-12-29 design conversation"]
---

# Decision: OpenSubsonic-only client surface, /api dropped

User reconsidered the goal mid-design (2026-12-29): "the entire point of this was to
be able to use navidrome... if i log in into feishin with opensubsonic, will it also
support the local navidrome backend? will it support the jellyfin integration if we
add?" Both answers were yes, so the native `/api` build (Phase 3b, scoped as A/B/C)
was cancelled before any implementation.

See also:
- `music/fugue-fork-investigation.md` (fork outcome, updated same day)
- `music/invariant-octo-fiesta-implements-only-the.md` (feasibility fact that would
  have forced a fugue-side translation layer — now moot)
- `gotchas/gotcha-subsonic-token-auth-feishin-sends.md` (the search fix that lives
  in the retained /auth/login machinery)
