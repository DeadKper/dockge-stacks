# Fugue search3 relevance ranking

**Status**: approved design, awaiting implementation plan
**Scope**: fugue fork (`music-relay`/`main`), search3 merge path only
**Date**: 2026-12-29

## Problem

Fugue merges search3 results from multiple backends first-come-first-served
(backend order in `fugue.toml`), then dedups. Two failure modes observed live:

1. **Provider relevance destroyed.** fiesta-dz and fiesta-yt return
   provider-relevance-ordered lists (verified: `feel good inc` → exact hit
   first, then related Gorillaz tracks on yt, covers/variants after on dz).
   The merge flattens that into arrival order, and a heavy backend's many
   results flood the result window (user saw 263 results with Gorillaz
   buried mid-list).
2. **Typos.** `clint eastwod` matches nothing exactly; providers may still
   rank well, but fugue has no notion of near-matches when reordering.
   `light`/`ligth` transpositions are normal user behavior.

Providers send **no** relevance/score fields in search3 entries (verified
against fiesta-dz/yt: only `id, name/title, albumCount, ...`). Ranking must
be computed in fugue from strings + backend list position.

## Design

### Data verified (2026-12-29, live probes)

- fiesta-dz `search3?query=feel good inc`: song[0] = exact match, artist
  `Gorillaz`; covers/remixes later. Provider-relevance ordered.
- fiesta-yt same query: exact match first, then other Gorillaz tracks
  (`Clint Eastwood`, `DARE`) — provider "related tracks" ordering.
- Entry fields carry no score; ordering is the only relevance signal.
- Navidrome ordering unverifiable (library empty). Treated as unsorted.

### Scoring

Per merged item (song or artist):

```text
score = provider_position_score + token_match_bonus

token_match_bonus = Σ over (query_token, field_word) pairs:
    token_score × similarity × field_mult

similarity:
  1.0                exact match after folding (normalize()/artist_key())
  1 − dist/max_len   Levenshtein ratio (implemented in fugue, no dep)
  0                  below threshold 0.5

field_mult: title 1.0 (fuzzy ×0.9), artist 0.8, album 0.5
```

- Fuzzy example from user: `eastwod` vs `eastwood` → 7/8 chars →
  `token_score × 7/8 × 0.9` on title.
- Levenshtein is hand-rolled (~20 lines DP on `&str`, `&[u8]`), placed in a
  new `relevance` module next to `dedup::matcher`'s `normalize()`. No new
  dependency. Folding ensures `ligth`→`light` matches after accent/apostrophe
  normalization.
- Tokenization: query split on whitespace; field words split on whitespace
  and common separators (dash, slash, dot). Empty tokens ignored.

### Position decay (provider order preserved)

For backends configured `search_sorted_by = relevance` (fiesta-dz, fiesta-yt —
verified; navidrome defaults `false`):

- Position score decays per rank: `provider_position_score = base × 0.85^rank`
  (rank 0-based). The provider's #1 stays effectively first; rank 10+ is far
  below any multi-token match.
- `base` = backend weight × constant so weights compare across backends.
- For `search_sorted_by = false` backends: no position score; token bonus
  only.

### Same-artist clustering (the Gorillaz case)

 fiesta-yt's list is `Feel Good Inc. → Clint Eastwood → DARE` — provider-
 related Gorillaz tracks that must not be displaced by other backends'
 covers/remixes of the same title.

- After an anchor establishes an artist (entry score ≥ 0.8 × best-so-far),
  later entries with the same `artistId`/`artist_key` get
  `score × 0.85^(group_rank)` instead of independent scoring — the group
  stays clustered behind the anchor.
- Title containing anchor title + `(cover|remix|feat|live)` (case-insensitive)
  → additional ×0.8 decay (covers sink below originals within the group).
- The artist name's own token match adds a bonus to both song and the artist
  card; artist cards also inherit `0.6 × best song score` from their group,
  so `Feel Good Inc` lifts the Gorillaz artist card in Feishin's combined
  search view (the phone case).

### Merge ordering and ties

- Final order: descending `score`.
- Tie-break chain (user-specified):
  1. backend weight (higher first)
  2. backend order as listed in `fugue.toml` (earlier wins) — covers exact
     ties between non-deduped songs from different backends
  3. arrival rank within backend
- Cross-backend duplicate songs dedup first (existing `dedup_by_raw_id`),
  keeping the higher-weight backend's entry; the survivor's score is the max
  of the collapsed entries'.

### Artists section

- Same scoring, fields = artist name only (+ inherited song score
  propagation, see above).
- Replaces today's alphabetical artist sort **only in search3**; browse lists
  (getAlbumList2 newest/alphabetical/random) keep their explicit sort
  semantics — untouched.

### Config

```toml
[backends.navidrome]
# ...existing...
search_sorted_by = "none"        # default: none | relevance

[backends.fiesta-dz]
search_sorted_by = "relevance"
```

Only this knob is configurable. All decay constants (0.85, 0.9/0.8/0.5 field
mults, 0.5 similarity floor, 0.8 anchor threshold, 0.6 artist propagation)
are hardcoded constants in the relevance module — tunable later in code, not
config sprawl.

## Acceptance

1. `cargo test` — unit tests in the new relevance module: Levenshtein
   (`eastwod`/`eastwood` = 0.875, `light`/`ligth` after folding = 1.0),
   field multipliers, position decay ordering, same-artist clustering,
   cover extra-decay, tie-break chain, `search_sorted_by=false` bypass.
2. Local mock probe: two mock backends, one relevance-ordered, one not;
   merged order respects position decay for the first, token scoring for
   the second, tie broken by toml order.
3. Live probe after deploy: `feel good inc` → Gorillaz exact match first,
   Gorillaz group clustered, dz/yt covers below; `clint eastwod` fuzzy
   resolves to `Clint Eastwood` near top.
4. User confirmation from Feishin phone search: Gorillaz card + song visible
   at top for `feel good inc`.

## Non-goals

- No index/search engine (typesense/meilisearch) — result sets are small
  (≤1000 items window), scoring is O(tokens × words × items), trivially fast.
- No client changes; OpenSubsonic order is what Feishin renders.
- getAlbumList2 / getStarred2 / getIndexes ordering untouched.
