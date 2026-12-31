---
title: "octo-fiesta-image: A/B builds at historical refs + rebasing patches onto upstream drift"
type: pattern
topic: patterns
summary: How to build a historical octo-fiesta patch set for A/B testing (workflow_dispatch ref + upstream_ref, fork-<sha> tag only) and how to rebase a patch when upstream drift breaks the daily build. Digest-record step always 403s — read digests from build logs.
tags: [octo-fiesta, ci, patching, a-b-testing, upstream-drift]
updated: 2026-12-31
files:
  - ../octo-fiesta-image/.github/workflows/build.yml
  - ../octo-fiesta-image/replaygain.patch
claims:
  - id: ab-tooling
    status: verified
    support: live-build
    evidence:
      - kind: command
        ref: "gh workflow run build.yml -f ref=<repo-sha> -f upstream_ref=<upstream-sha>; run 52897624552 built fork-96a9f1876f593931bf43935b2bfec50454631d71 digest sha256:7aa15998..., suite 1143/0"
      - kind: file
        ref: ../octo-fiesta-image/.github/workflows/build.yml
  - id: upstream-pin-required
    status: verified
    support: failed-build
    evidence:
      - kind: command
        ref: "run 52896690543 (ref only, no upstream pin): 'Patch yturl-search.patch no longer applies to upstream HEAD' — patches are diffs against a specific upstream state"
  - id: patch-set-from-ref
    status: verified
    support: code-read
    evidence:
      - kind: file
        ref: ../octo-fiesta-image/.github/workflows/build.yml
      - kind: command
        ref: "git ls-tree 96a9f18 --name-only → yturl-search.patch only; current main carries yturl+replaygain+dockerfile-ffmpeg — the loop must enumerate the ref's files, so a ref build applies only that ref's patch set"
  - id: rg-rebase-procedure
    status: verified
    support: live-build
    evidence:
      - kind: commit
        ref: "octo-fiesta-image@d8262ed"
      - kind: command
        ref: "git apply --reject → 1 reject (SubSonicController hunk; upstream moved externalResult assembly into a found/limits initializer); re-inject after it; diff base..HEAD → new patch; clean-clone chain yturl→replaygain→ffmpeg green; run 52898714578 suite 1163/0, :latest = sha256:fb1f55df6464"
  - id: digest-record-always-403
    status: verified
    support: failed-build
    evidence:
      - kind: command
        ref: "runs 52897245733 + 52898714578 + all prior: 'Commit digest record … The requested URL returned error: 403' — image already pushed by build+push; read the digest from the log line '<tag>: digest: sha256:…'"
---

## Why

Patches in `octo-fiesta-image` are diffs against a specific upstream
state. Two failure modes surfaced 2026-12-31:

1. Building a historical ref without pinning upstream → `patch does not
   apply` (upstream moved on since the ref was made).
2. Upstream drifting past our daily patch target → the scheduled build
   fails until a patch is rebased.

## A/B build at a historical ref

`workflow_dispatch` on `build.yml` takes:

- `ref` — this repo's commit whose **patch set** to build. The workflow
  checks out that ref, enumerates `*.patch` files present in it (not the
  current list — a historical ref carries its own set), and pushes
  **`fork-<full-sha>` only**, never `:latest`.
- `upstream_ref` — required with `ref`: pins `V1ck3s/octo-fiesta` to the
  commit the patches were written against. Find it from the clone
  history (`git log --before=<date>`) — the ref era's last upstream
  commit, e.g. `abef519` for the Dec-28/29 wave.

Example (the ink-search A/B test):

```sh
gh workflow run build.yml -f ref=96a9f1876f593931bf43935b2bfec50454631d71 \
  -f upstream_ref=abef519dcddc0c959b4241fcb11e4494c7b3012b
```

## Rebase procedure (upstream drift)

1. Clone upstream fresh; check out the new base (e.g. `f791d28`).
2. Apply the chain in order: `yturl-search.patch` first (replaygain was
   split out of it and depends on its code), then the failing patch with
   `--reject`.
3. Hand-fix only the rejected hunks (this rebase: upstream restructured
   search3's external-result assembly into a `found`/limits initializer;
   the RG enrichment injects right after it).
4. `git diff <base>..HEAD > <patch>`; verify the whole chain on a clean
   clone before committing.

## Digest record gotcha

The `Commit digest record` step 403s on every run (permissions issue,
pre-existing) — it never blocks the image. Read the digest from the
**Build and push** log line: `<tag>: digest: sha256:…`.
