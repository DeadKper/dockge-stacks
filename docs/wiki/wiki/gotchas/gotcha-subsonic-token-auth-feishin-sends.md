# Auth: Feishin sends Subsonic tokens for search even in Navidrome mode

Verified on deploy v0.2.0-music.6 (fugue fork, 2026-12-28).

## Behavior

Feishin with server-type=Navidrome logs in via `POST /auth/login` and uses
`x-nd-authorization` for native `/api/*` calls — but **search** goes through
the Subsonic path with `u/t/s` built from the login response's
`subsonicToken`/`subsonicSalt` (md5 of the session password), **without** the
header. Logs confirmed: `auth ok user=... method=relay` followed by
`source=None` 401s on passthrough backends.

## Consequence before fix

Token md5 is unrecoverable → `client_auth_from_params` maps it to
`ClientAuth::ApiKey` → `AuthenticatedUser::auth_source()` returns
`AuthSource::None` → passthrough backends (fiesta-dz/yt) get no credentials →
401 → fanout `succeeded=1/3` (navidrome only, whose library was empty) →
user-visible instant 0 search results despite successful login.

## Fix (commit 7904bf3)

`session::resolve_session_creds(state, username, token, salt)`: scans live
login sessions; if a session matches `e.username == username` and
`md5(e.password + salt) == token`, returns `ClientAuth::Plain` with the
session's plaintext password. Wired in `AuthenticatedUser::from_request_parts`
**before** relay validation (only for u/t/s requests). Verified on deploy:
`auth ok method=session-token`, `fan_out succeeded=3/3`, fiesta content in
search results.

## Invariants

- Fully generic: matches the request's own `u` param; any navidrome user works
  (no user is hardcoded in production code; `missael` appears only in test
  fixtures).
- Wrong-salt or unknown user → falls through to relay validation (not an
  error). The session-token match is opportunistic.
- Tokens derive from the login response fugue itself issued, so only clients
  that logged in through fugue can match — a third-party token can't forge it
  without knowing the password.

## Related

- `music/fugue-fork-investigation.md` — design decisions D5 (relay-hostile
  token clients), acceptance 23(b).
- `gotchas/deploy-image-tags-and-registry.md` — deploy mechanics.
