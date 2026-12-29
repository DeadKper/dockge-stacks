---
title: "Fugue ranked search3 merges"
type: architecture
topic: music
summary: "How fugue v0.2.1's ranked search3 merge works: RRF + text bridge, run decay, cover guard, artist-card inheritance, and the two bugs caught while landing it."
tags: [fugue, search, ranking, subsonic]
updated: 2026-12-29
files:
  - fugue/src/subsonic/models.rs
  - fugue/src/subsonic/search.rs
  - fugue/src/subsonic/relevance.rs
  - fugue/src/config.rs
---

Source: raw session capture `raw/sessions/2026-12-29-session-2026-12-29-030049.md`,
design spec `docs/specs/2026-12-29-fugue-search-ranking.md` (stacks repo),
commits 43e0287..a5da0bf on fugue main.

## Scoring contract

Final score = `weight_norm / (rrf_k + rank) + text_score / text_bridge_div`,
where rank is the item's 0-based index in the backend's own list and
`weight_norm = weight / max_weight`. The text score sums per-field
(title ×1.0, artist ×0.8, album ×0.5) best token-pair contributions capped at
`pair_cap_per_field`, uses Damerau-Levenshtein ratio with dedup-style folding,
filters below `similarity_floor`, and discounts sub-exact matches by
`fuzzy_mult`. Defaults: rrf_k 10, text_bridge_div 10.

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

## Verification state (2026-12-29)

Deployed v0.2.1-music.2 on the VPS (compose pin 679fbb3), fiesta-dz and
fiesta-yt patched with `search_sorted_by = "relevance"` in the live config
(backup `fugue.toml.v0.2.0.bak`). Probes: session-token login reaches all
backends (fan_out succeeded=3/3), ranked order preserved, page 2 returns
exactly songCount items, bad relay tokens rejected with error 40.
Suite: 85 tests passing.
