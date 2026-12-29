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

token_score = 1.0 per query token (normalized unit)
token_match_bonus = Σ over (query_token, field_word) pairs:
    token_score × similarity × field_mult, capped at the best 2 pairs
    per field (a 40-word bio must not outscore a 3-token title)

similarity:
  1.0                       exact match after folding (normalize()/artist_key())
  a 0..1 similarity  the ONLY contract: any reasonable per-pair algorithm
                     returning [0, 1]; the score multiplies it
                     (`token_score × sim × field_mult`). The user's 7/8
                     example was illustrative, not a locked formula.
                     Chosen algorithm: Levenshtein ratio
                     (`1 − dist/max_len`) — transposition-aware via
                     Damerau extension (~2 lines) if needed later;
                     `light`/`ligth` = 0.8 (Damerau) / 0.6 (plain)
  0                          below threshold 0.5

Reconciliation (review round 2): the user's 7/8 was an example; the contract
is "algorithm returns 0..1, used as the scoring distance multiplier".
Damerau-Levenshtein chosen (handles transpositions, the common typo class);
plain Levenshtein acceptable as v1.

field_mult: title 1.0 (any similarity < 1.0 → ×0.9), artist 0.8, album 0.5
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
  (rank 0-based). The provider's #1 stays effectively first.
- `base` = backend weight × 10 (worked calibration: dz w10 rank 0 = 100;
  rank 10 = 19.7; a 3-token exact title match = 3.0). Provider rank always
  dominates token bonus for relevance backends — token bonus exists to
  break ties and lift cross-backend duplicates, never to reorder a sorted
  provider's head of list.
- For `search_sorted_by = false` backends: no position score; token bonus
  only.

### Pagination interaction (review round 1 addition)

- Fugue always fetches the backend prefix `0..min(offset+count, 1000)` —
  the existing prefix-window mechanics already do this; ranked position
  decay requires rank = index in the backend's FULL list, never a mid-list
  offset. Restated here as a hard rule so a planner cannot regress it.
- Ranked output is computed over the full merged prefix, then sliced
  `[offset, offset+count)` for the client.
- Cache semantics: ranked searches (any offset) bypass search_cached (the
  existing cache-skip rule). Consequence, accepted explicitly: page 2
  re-fetches live backend data, so provider order drift between requests
  can duplicate/drop items across pages. Stability would require a cached
  ranked snapshot per query (TTL), which is NOT built now — revisit if
  users report page-boundary duplicates.

### Same-artist proximity decay (the Gorillaz case), NOT hard clustering

 fiesta-yt's list is `Feel Good Inc. → Clint Eastwood → DARE` — provider-
related Gorillaz tracks adjacent in the provider's own list.

User correction (round 2): this is NOT hard clustering. It must never lift a
group of songs wholesale, and it must never block independent strong matches
from other artists (e.g. `feed the machine` — Poor Man's Poison is the most
popular, but other artists' versions must still surface; only the backend's
own adjacency tells us the provider grouped them).

- Grouping key: `artist_key()` only (artistIds differ per backend; the key
  folds spellings cross-backend).
- Decay applies ONLY within a single backend's contiguous run: when a
  backend returned same-artist entries adjacent in its own list, entries
  after the first in that run get `own token score × 0.85^(run_position)`
  — a per-item penalty proportional to how close the backend placed them,
  never a group lift. The item's own token score stays the basis, so an
  independently strong match from another artist still outranks decayed
  neighbors.
- Cross-backend: no decay between backends — a dz entry with a great token
  match is never penalized because yt also returned that artist.
- Cover/remix sink: title containing the run anchor's title plus
  `(cover|remix)` (case-insensitive) → additional ×0.8 decay. `feat|live`
  dropped per round-2 review (user locked cover|remix).
- Severity guard (user, round 3): the penalty must never be so severe that
  covers/remixes from other backends rank ABOVE the anchor artist's own
  original. Guard: a cover-tagged entry's final score is capped below the
  anchor's original's score (cap = anchor original's score × 0.95), so
  covers can never leapfrog the artist's true original regardless of which
  backend they came from.
- The artist name's own token match adds a bonus to both song and the artist
  card; artist cards also inherit `0.6 × best song score` from their
  strongest song, so `Feel Good Inc` lifts the Gorillaz artist card in
  Feishin's combined search view (the phone case).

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
- Tie-break 1 (weight) note: for relevance backends weight already sits in
  `base`, so the tie-break mostly governs non-sorted backends and exact
  cross-backend ties. Worked example: yt w5 rank 0 (score 50, base=5×10)
  vs dz w10 token-bonus-only entry scoring 3.0 → yt wins on score, weight
  tie-break never reached; two non-sorted entries both at 3.0 → weight
  (15 vs 10) decides; identical weights → toml order.

### Artists section

- Same scoring, fields = artist name only (+ inherited song score
  propagation, see above).
- Replaces today's alphabetical artist sort **only in search3**; browse lists
  (getAlbumList2 newest/alphabetical/random) keep their explicit sort
  semantics — untouched.

### Config

Per-backend sort expectation:

```toml
[backends.navidrome]
# ...existing...
search_sorted_by = "none"        # default: none | relevance

[backends.fiesta-dz]
search_sorted_by = "relevance"
```

All scoring constants are configurable under `[scoring]` (user decision,
round 3) so tuning needs no code rewrite:

```toml
[scoring]
position_decay = 0.85            # per-rank multiplier for relevance backends
similarity_floor = 0.5           # below this, a token contributes 0
fuzzy_mult = 0.9                 # title similarity < 1.0
title_mult = 1.0
artist_mult = 0.8
album_mult = 0.5
proximity_decay = 0.85           # same-artist contiguous run, per position
cover_sink = 0.8                 # extra multiplier for (cover|remix) titles
cover_cap_fraction = 0.95        # cover final score <= anchor original × this
artist_card_inherit = 0.6        # artist card gets best-song-score × this
token_score = 1.0                # per query token
pair_cap_per_field = 2           # best-N token/word pairs counted per field
```

Every key has a default equal to the value shown; an absent `[scoring]`
section is valid. Unknown keys are rejected at load (typo protection). The
weight itself stays per-backend (`backends.<name>.weight`) as today.

## Acceptance

1. `cargo test` — unit tests in the new relevance module: Levenshtein
   (`eastwod`/`eastwood` = 0.875, `light`/`ligth` after folding = 1.0),
   field multipliers, position decay ordering, same-artist proximity decay (within-backend contiguous runs only),
   cover extra-decay, tie-break chain, `search_sorted_by=false` bypass,
   artist-card inheritance (0.6 × best song score).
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
