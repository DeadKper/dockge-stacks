---
title: "stacks env update renders real secrets into the LOCAL worktree — commit sweeping swept them"
type: gotcha
topic: gotchas
summary: The Dec-22 .env leak root cause: `stacks env update` generates secrets locally (LLDAP/Vaultwarden/Tailscale generators) and writes .env into the local repo, renaming .env.example to .env.bkp-<ts>. A broad `git add -A` committed both (4863a2f, 18:54 local). VPS was never involved. Backstop now: gitleaks CI on every push (86dd453); history purged + force-pushed (main e9f3a92, nav f9e4109, authelia 0af2bee) 2026-12-31.
tags: [security, stacks, env, git, secrets]
updated: 2026-12-31
claims:
  - id: local-render
    status: verified
    support: forensics
    evidence:
      - kind: commit
        ref: "4863a2f (in /tmp/pi/dockge-pre-purge-20261231.bundle; purged from origin)"
      - kind: file
        ref: stacks.py
      - kind: file
        ref: lib/env.py
  - id: purge-verified
    status: verified
    support: live-probe
    evidence:
      - kind: command
        ref: "fresh clone: git log --all -- .env* empty; leaked blob 372fb8ae 0 refs; force-pushes e9f3a92/f9e4109/0af2bee"
---

## The mechanism

`stacks env update` (`cmd_env_update` → `lib/env.py`) does more than
reconcile keys: its generators **create real secrets on the machine that
runs it** (LLDAP JWT, admin passwords, Vaultwarden token, Tailscale auth
keys), writes them into `STACKS/.env`, and on first render renames
`.env.example` → `.env.bkp-<timestamp>`. Running it on the dev machine
means the secrets materialize **in the git worktree** — one broad
`git add -A` later they're in history, even though the VPS (where the
values "really live") never had the repo or a push key.

The leak commit: `4863a2f` Dec 22, 18:54 local (-0700) — the bkp
filename's timestamp (`20261222-182934`) matches the preceding commit's
minute, tying both to the same local `env update` run.

## Defenses

- **gitleaks CI** (`.github/workflows/secrets-scan.yml`, commit `86dd453`
  + `c313812`): full-history scan on every push/PR.
- **History purged** 2026-12-31 via `git filter-repo --invert-paths` on
  `.env` + `.env.bkp-20261222-182934`, force-pushed to
  main/navidrome-overlay/authelia; verified empty from a fresh clone.
  `.env.example`'s blob remains (placeholders only — not a leak).
- **Untested hardening idea** (provisional): render `.env` to a scratch
  path and atomic-move, plus a gitignore-verified guard in
  `cmd_env_update`, so a broad `git add -A` can never pick it up.

## Rotations

All leaked values (LLDAP JWT + admin password, Vaultwarden admin token,
both Tailscale auth keys, navidrome ADMIN_PASSWORD) were treated as
compromised; rotation was done by the user.
