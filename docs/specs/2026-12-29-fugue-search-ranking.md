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

### Scoring: reciprocal-rank fusion + text bridge

Provider ordering is fused with reciprocal rank fusion (RRF) plus a text
bridge term (algorithm comparison round 3; five candidates simulated against
a live-shaped merge — user-div, additive, multiplicative, pure RRF, RRF+text;
the four losers and their numbers are in the raw session capture):

```
rrf_scale = (weight_norm + search_boost) / rrf_k
final     = rrf_scale / (1 + rank) + text_score / text_bridge_div

weight_norm   = weight / max_weight        (heaviest backend = 1.0)
search_boost  = per-backend additive numerator boost (default 0)
rank          = item's index in the backend's own list (0-based)
```

CORRECTED 2026-12-30 (implementation review): the originally-specified shape
`weight_norm / (rrf_k + rank)` was never what shipped — the binary computes
`rrf_scale / (1 + rank)` with `rrf_scale = weight_norm / rrf_k` (models.rs),
then `search_boost` joins the numerator (plan 2026-12-30 Step 1). Recomputed
worked rows under the shipped shape: yt (w5/15, k=10) rank1 = 0.333/10/2 =
0.0167 + text; rank3 = 0.333/10/4 = 0.0083 + text. The `clint eastwod`
acceptance conclusion survives the correction.

- Position is a reciprocal, not an exponential: rank 0 = w/k, rank 10 =
  w/(11k), rank 50 = w/(51k) — each rank down is worth less, smoothly, never
  zero.
  Position is meaningful at every depth (rank 50 still carries ~1/6 of rank 0's
  order value, unlike exponential decay's cliff).
- Weight is orthogonal to position: it scales the whole order term, so a
  heavier backend's #1 and #50 both beat the lighter backend's equivalents —
  trust, applied uniformly down the list.
- `text_score` (the token/fuzzy/proximity machinery below) is a BRIDGE term:
  it cannot reorder a provider's head-of-list by itself (rank-0 terms are
  ~0.1-0.4, three full tokens ≈ 0.3 with default div 10), but a clearly
  stronger match can cross backends (typo `clint eastwod` → fuzzy yt entry
  0.261 beats a dz rank-0 weak coincidence 0.167).
### Text score definition (review round 5 addition)

```
text_score = Σ over fields: min(field_pairs, pair_cap_per_field)
                       × token_score × field_mult × similarity
             then × proximity_decay^run_position   (same-artist adjacency only)
             then × cover_sink                     (if title matches (cover|remix))
```

- Fields and multipliers: title `title_mult`, artist `artist_mult`, album
  `album_mult`; similarity < 1.0 on a title additionally ×`fuzzy_mult`.
- `similarity` = Damerau-Levenshtein ratio, `1 − dist/max_len` with
  transposition counting as dist 1 — the 0..1 scoring multiplier (user
  decision: contract-based, algorithm ours). `eastwod`→`eastwood` ≈ 0.875;
  `light`/`ligth` = 0.8.
- `pair_cap_per_field`: at most the best N token/word pairs per field count
  toward the sum (a 40-word bio cannot outscore a 3-token title).
- The artist name's own token match contributes through the artist field of
  songs and directly for artist cards (the "artist relevance bonus").
- Proximity and cover modifiers apply BEFORE the `/text_bridge_div`
  division (fleet review: the earlier `2.16 = 2.7 × 0.8` row omitted the
  proximity multiplier a rank-1 in-run cover necessarily carries; corrected
  to 2.7 × 0.85 × 0.8 = 1.836, final 0.2445).

- `rrf_k` and `text_bridge_div` are the two order-vs-relevance dials:
  raise `text_bridge_div` to trust provider order more; lower it to let text
  matching reorder more aggressively.

Worked acceptance numbers (defaults: weights nav 15/dz 10/yt 5 →
weight_norm 1.0/0.67/0.33, rrf_k 10, bridge div 10):

| case | term breakdown | final |
|---|---|---|
| yt rank0 original (text 3.0) | 0.33/10 + 0.30 | 0.333 |
| dz rank0 same song (text 3.0) | 0.67/10 + 0.30 | 0.367 — dedup keeps dz slot |
| yt rank1 related artist (text 1.5) | 0.33/11 + 0.15 | 0.180 |
| dz rank1 cover, WITHIN same-artist run (text 2.7 × proximity 0.85 × sink 0.8 = 1.836) | 0.67/11 + 0.1836 | 0.2445, capped below anchor |
| dz rank1 cover, NO same-artist run (cross-backend fixture: sink does not apply, tag only drives cap) | 0.67/11 + 0.27 | 0.331 pre-cap, capped below anchor |
| nav rank0 perfect (text 3.0, `search_sorted_by=none`) | no rank term + 0.30 | 0.300 |
| yt rank3 fuzzy `clint eastwod` (text 2.36) | 0.33/13 + 0.236 | 0.261 — beats dz rank0 weak 0.167 |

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
- Cover/remix sink: title containing the run anchor's title plus a
  parenthetical group whose word is `cover` or `remix` (case-insensitive;
  paren-context — bare words like "Cover Me" or "Discovery" do not match)
  → additional ×0.8 decay. `feat|live` dropped per round-2 review (user
  locked cover|remix).
- Severity guard (user, round 3): the penalty must never be so severe that
  covers/remixes from other backends rank ABOVE the anchor artist's own
  original. Guard (round-5 fix, applies cross-backend): ANY entry whose
  folded title contains a parenthetical group whose word is `cover` or
  `remix` (case-insensitive; paren-context — "Cover Me"/"Discovery" do not
  match) is tagged as a cover independent of runs, and its final score is
  capped below the best-scoring
  non-cover entry with the same `artist_key()` — cap = that entry's score ×
  `cover_cap_fraction` (0.95). A dz cover with no same-artist run is still
  capped against the yt/nav original of the same artist.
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
- Tie-break 1 (weight) note: under RRF+text, weight already scales the
  order term, so the tie-break mostly governs exact cross-backend ties.
  Worked example: yt rank0 (0.333) vs dz rank0 same text (0.367) → score
  decides, weight never reached; two entries with equal final score from
  different weights are impossible unless text differs to cancel it —
  when final scores tie exactly, weight decides; identical weights →
  toml order; identical toml position → arrival rank.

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
rrf_k = 10                       # RRF smoothing constant (order-term scale)
text_bridge_div = 10             # text bridge divisor (order-vs-relevance dial)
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
pair_cap_per_field = 3           # best-N token/word pairs counted per field
max_weight = 15                  # weight_norm denominator = heaviest backend weight
```

Every key has a default equal to the value shown; an absent `[scoring]`
section is valid. Unknown keys are rejected at load (typo protection). The
weight itself stays per-backend (`backends.<name>.weight`) as today.

## Acceptance

1. `cargo test` — unit tests in the new relevance module: Levenshtein
   (`eastwod`/`eastwood` = 0.875, `light`/`ligth` = 0.8 (Damerau transposition)),
   field multipliers, RRF order-term ranking, same-artist proximity decay (within-backend contiguous runs only),
   cover extra-decay, tie-break chain, unsorted-backend text-only contribution (`search_sorted_by=none`),
   artist-card inheritance (0.6 × best song score).
2. Local mock probe: two mock backends, one relevance-ordered, one not;
   merged order respects RRF position for the first, text scoring for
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
