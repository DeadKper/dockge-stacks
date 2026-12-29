# Deploy gotchas: image tags, registry auth, container networking

Evidence from the 2026-12-28 fugue fork deployment (VPS homelab, compose stack `music`).

## Stale image tags on compose pull

`docker compose pull` on the VPS serves a cached digest when a tag was force-moved
(tag re-pointed to a new image with the same name). Symptom: container still runs
old code after push + `compose pull && up -d`.

Fix that works:
1. Bump to a **new tag per code change** (v0.2.0-music.1 → .2 → .3 ...), never force-move.
2. On the VPS run `git fetch origin && git reset --hard origin/<branch>` **before**
   `docker compose pull`, so compose.yaml's pinned tag is current when pull runs.
3. Verify what actually runs: `docker inspect <c> --format {{.Config.Image}}` and
   compare digest with the local push output.

## GHCR anonymous pull of a fresh private package

First pull of `ghcr.io/deadkper/fugue` from the VPS failed with
`error from registry: unauthorized` — GHCR denies anonymous pulls until the
package is linked/public. Workaround used: `gh auth token | docker login
ghcr.io --username DeadKper --password-stdin` on the VPS (token piped over ssh;
never echoed).

## Navidrome ping needs `v`

`/rest/ping` without `v` returns XML `error code="10" missing parameter: 'v'`.
Any relay/validation caller must forward `v` (and `c`) along with `u/t/s/p`.
This bit fugue's relay validation twice (JSON-only parse first, missing v second).

## Library layout on the VPS (context for empty results)

- `/srv/music/library` — navidrome's musicfolder mount — contains **0 files**
  (`getScanStatus count=0`).
- Actual files: `/srv/music/streamed/deezer/**` (8 flac, fiesta-dz download
  cache; only fiesta-dz mounts it).
- So navidrome-only degraded search legitimately returns nothing.

## Container DNS

Host `curl http://navidrome:4533` fails (no DNS on host netns); use
`docker exec fugue wget ...` to probe backend URLs from inside the network.
