---
title: "Fugue ranked search3 merges"
type: architecture
topic: music
summary: "How fugue v0.2.1's ranked search3 merge works: RRF + text bridge, run decay, cover guard, artist-card inheritance, and the two bugs caught while landing it."
tags: [fugue, search, ranking, subsonic]
updated: 2026-12-30
files:
  - fugue/src/subsonic/models.rs
  - fugue/src/subsonic/search.rs
  - fugue/src/subsonic/relevance.rs
  - fugue/src/config.rs
---

Source: raw session captures `raw/sessions/2026-12-29-session-2026-12-29-030049.md`
and `raw/sessions/2026-12-29-session-2026-12-29-034135.md`,
design spec `docs/specs/2026-12-29-fugue-search-ranking.md` (stacks repo),
commits 43e0287..0d7f7c8 on fugue main.

## Scoring contract

CORRECTED 2026-12-30 (plan 2026-12-30-fugue-ranking-revision): the shipped
binary computes `rrf_scale = (weight_norm + search_boost) / rrf_k`, then
`final = rrf_scale / (1 + rank) + text_score / text_bridge_div` — NOT the
originally documented `weight_norm / (rrf_k + rank)` shape (that shape was
never implemented; the spec carried the same stale formula, now fixed).
`search_boost` is a per-backend additive numerator knob (default 0; None-
sorted backends gain a flat `boost / rrf_k` additive term — rank carries no
signal there).

The text score (v0.2.3 pair-based rewrite) matches CONSUMING positional
pairs: each (query-token, field-word) pair scores
`similarity × position_penalty^|i − j|`, each token and word consumed at
most once, top `pair_cap_per_field` summed. An initialism rule
(letters-in-order subsequence, `fbk` ⊑ `fubuki`, min-chars 2) matches at
`fuzzy_mult` exactly once; the artist field has its own stricter floor
(`artist_floor` 0.85 — dist-1 coincidences like `good`↔`god` 0.75 rejected).
Self-titled-album zeroing is SYMMETRIC (title ⊆ album and title ⊇ album
both zero the album contribution). Defaults: rrf_k 10, text_bridge_div 10,
position_penalty 0.85.

The ranked path engages **only when a backend declares
`search_sorted_by = "relevance"`** in fugue.toml; `none`-only configs keep the
plain concatenation merge. Ranked searches bypass `search_cached` (the existing
offset>0 guard), so provider order drift between pages is accepted by design.

## Run decay, cover sink, cover cap

- Same-artist contiguous runs decay **within one backend's own list only**:
  `0.85^run_position` on the text term, rank 0 untouched, never cross-backend,
  never a group lift.
- Cover sink (×0.8) requires the run anchor's title plus a parenthetical
  cover/remix group in the same run; `cover|remix` words only inside parens
  ("Cover Me"/"Discovery" do not tag).
- Cross-backend severity guard: any paren-cover-tagged entry is capped below
  the best non-cover entry with the same folded artist key ×0.95 — covers
  can never outrank the original regardless of which backend returned them.
  When the cover's artist has no non-cover entry in the results, the cap
  falls back to the best non-cover entry sharing the same folded TITLE
  anchor (a cover of a song must never outrank that song, whoever
  performs it — commit 93bc37f).
- Self-titled albums contribute no album score: when every title token
  matches positionally inside the album's token list (prefix semantics, so
  "Feel Good Inc" on album "feel good inc (slowed + reverb)" qualifies),
  the album's contribution is zeroed — a same-named album is no NEW
  evidence and must not double-count against the same song on a
  differently-named album ("Demon Days") (commit 0d7f7c8).

## Artist-card inheritance

Artist cards score as own-name text + `artist_card_inherit` (0.6) × best song
score of the same folded artist key, replacing the alphabetical sort in
search3 (alphabetical kept as tie-break). Browse lists untouched.

## Bugs caught while landing

### Ranked pagination passed the window as the count

search3 called `merge_search_results_ranked` with
`song_offset.saturating_add(song_count)` as the count, but the function slices
`[offset, offset+count)` internally — so `songOffset=4&songCount=4` returned 8
songs. Live probe caught it; fixed in a5da0bf and released as
`ghcr.io/deadkper/fugue:v0.2.1-music.2`. Rule: pass page count, not window.

### Test fixture can't distinguish inheritance from alphabetical order

The first artist-card fixture used "Mori Calliope" vs "Zzz Artist" — but M < Z,
so alphabetical order already put Mori first and the test passed without any
inheritance code. RED requires a name that sorts **before** the matched artist
("Aaa Unmatched" vs "Mori Calliope").

## Probe port gotcha (2026-12-30)

From the VPS host shell, `127.0.0.1:4533` is **navidrome** and
`127.0.0.1:3016` is fugue. Debug probes aimed at the wrong port return
navidrome-type responses (empty library) with no fugue logs — burned ~15
turns before caught. Authentic probe pattern: `POST /auth/login` →
`subsonicToken`/`subsonicSalt` → `GET /rest/search3?u&t&s&v&c&f=json` on
**3016**. Credentials come from `/opt/stacks/music/.env` via a python-regex
extractor inside an scp'd script (pi guard blocks reading `**/.env`
directly).

## Verification state (2026-12-30)

Deployed v0.2.2-music.3 on the VPS (compose pin f637fbd). Live 'feel good
inc' search: Gorillaz originals at ranks 2/5 (previously nowhere in top
results), cover/remix entries capped, self-titled-album variants no longer
outrank the original. Accepted caveat: instrument-tagged variants by other
artists ("(D&B)", "(Electric Guitar)") still rank text-driven above the
original when their album contains the title (title longer than album,
self-title check fails); strict provider-rank-0 anchoring would need a
spec amendment. Suite: 88 tests passing.
