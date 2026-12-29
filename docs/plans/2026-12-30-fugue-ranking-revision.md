# Plan: fugue ranking revision — search_boost, pair matching, inflation kills

Companion to the compass discussion 2026-12-30 (feel-good-inc ranking
anatomy). All math verified against the live dz/yt payloads captured on the
VPS (`/tmp/dzraw.json`, `/tmp/ytraw.json` on homelab; the capture/probe
scripts lived in the unsaved 2026-12-30 session — treat re-capture as the
ground truth, see the persist-first prereq in Step 1).

## Problem statement (verified)

`feel good inc` ranked the original (dz rank 0) at rank 9 while
text-inflated variants by other artists (remix/instrumental/karaoke) took
the top. Three stacked causes, all verified numerically:

1. **Album double-count**: the TITLE carries extra paren tokens while the
   album is the clean name ("Feel Good Inc (feat. Ether) (Remix)" as
   title on album "Feel Good Inc (feat. Ether)") — title ⊇ album, so the
   existing prefix rule (title ⊆ album only, relevance.rs) never fires →
   +1.5 phantom. (A verbatim title/album pair IS already zeroed; the
   phantom lives in the title ⊇ album direction.)
2. **Spurious artist fuzzy**: none — real Damerau (OSA) gives
   `good`↔`code` = 0.25 (dist 3), rejected by the floor already; an
   earlier diagnosis value of 0.75 came from a wrong similarity function
   (difflib) in the offline simulation and is corrected here. The
   motivating band for `artist_floor` is mid-OSA artist coincidences:
   `good`↔`god` = 0.75 (dist 1) passes the 0.5 base floor and must not
   count as an artist match. (`good`↔`goat` is 0.5, NOT 0.75 — dist 2.)
3. **Per-token best-match is reusable and position-blind**: a word can
   serve several query tokens, and matching query-token-0 to the last word
   costs nothing.

Deep hits pay almost no RRF price (dz-r83 → ≈0.0008 in the code's shape
at k=10), so text artifacts win. Live-baseline note: the 2026-12-30 live
probe showed the originals at ranks 2/5 (v0.2.2-music.3); the ranked-order
anatomy here is computed from the captured payloads (`realsim.py`, real
Damerau AND the code's `/(rrf_k × (1+rank))` shape) — use the probe output
as the acceptance baseline, not the simulation alone.

## Accepted decisions (user, 2026-12-30)

- D1: position must matter more; knobs first, small steps (7/12 tried in
  simulation: not sufficient alone — crossover needs k≤3).
- D2: `search_boost` per backend, additive to the RRF numerator in the
  code's actual decay shape — the binary computes
  `rrf_scale / (1 + rank)` with `rrf_scale = weight_norm / rrf_k`
  (models.rs), NOT the spec-paper shape `weight_norm / (rrf_k + rank)`;
  the boost joins `rrf_scale`: `((weight_norm + boost) / rrf_k) / (1 + rank)`.
  Values: navidrome 5, deezer 4, yt 2. Heavier backends get more
  visibility on search. Applies to ALL backends regardless of
  `search_sorted_by` (user decision 2026-12-30: set it to 0 to disable
  for one backend). Magnitude note (recorded so probes are read
  correctly): a none-backend's boost lands as a flat `boost/rrf_k` — at
  k=10 that is 5/10 = 0.5 for navidrome, above the title-only text
  contribution 3.0/10 = 0.3; full multi-field text can reach 6.9/10 =
  0.69, so a title+artist+album-matching dz/yt hit can still outrank a
  weak-text navidrome hit. Intended effect (navidrome content on top
  for typical queries); revisit the knob if it over-flattens.
- D3: matching becomes pair-based: consuming (a word matched once cannot
  match twice), positional (query-token-0 → last-word is penalized),
  0–1 scale per pair.
- D4: initialism fuzzy — letters-in-order subsequence (`fbk` matches
  `fubuki`), gated by a min-chars knob.
- D5: position penalty per index distance is a TOML knob (default 0.85).
- D6: artist field gets its own stricter floor (default 0.85). Real OSA:
  `good`↔`code` = 0.25 is already below the 0.5 similarity_floor, so the
  motivating case for the knob is the 0.5–0.85 band (single-edit fuzzy
  artist coincidences like `good`↔`god` = 0.75): those must not count as
  artist matches.
- D7: album self-title zeroing becomes symmetric (title≈album in either
  direction).

## Changes

### Step 1 — `search_boost` (code; ships with the v0.2.3 release —
the knob needs a new binary, so the TOML values are set in Step 4 after
the image deploys; there is no config-only deploy path)

- `src/config.rs`: `BackendConfig.search_boost: Option<f64>` (default 0,
  validate ≥ 0); `src/proxy/backend.rs` `BackendClient` gains
  `search_boost: f64`.
- `src/subsonic/models.rs` `merge_search_results_ranked`: in the CODE's
  actual decay shape — `rrf_scale = (weight_norm + boost)/rrf_k`, then
  `rrf_scale/(1 + rank)` (the spec-paper `(w+b)/(k+r)` shape is NOT what
  the binary computes; changing shape would silently re-rank every
  config). Relevance branch: `((weight_norm + boost)/rrf_k)/(1 + rank)`.
  None branch: gains a flat `boost/rrf_k` additive term (today it is
  text-only).
- `src/subsonic/search.rs`: the only production caller threads per-backend
  boosts into the merge call (signature today takes `weights` only).
- `src/main.rs`: thread the field through `build_backends`/`check`.
- Prereq: persist the sweep inputs BEFORE any sweep — copy
  /tmp/dzraw.json, /tmp/ytraw.json (VPS) and the sim script into
  `docs/wiki/raw/music/` (they are /tmp-ephemeral; a VPS reboot breaks
  the verification chain). Re-capture live if missing.
- fugue.toml.example + README: document the knob; live VPS config gets
  navidrome 5 / fiesta-dz 4 / fiesta-yt 2.
- Gate (in-suite, not just parsing): FIRST re-verify the decay shape by
  reading models.rs — the RED merge-level tests must fail against the
  current binary's actual output, not the spec-paper shape. Then:
  merge-level unit test per branch — boosted relevance entry scores
  `((weight_norm + boost)/rrf_k)/(1 + rank)`; None entry gains exactly
  `boost/rrf_k`; and a boost-0 test asserting today's ordering is
  preserved exactly (regression guard — the offline payload sweep is
  NOT a regression guard). Config parsing gates: resolved defaults 0;
  negative rejected with a name-bearing error.
- Verification: sweep simulation on captured payloads (real Damerau,
  the code's decay shape) at the LIVE defaults k=10/div=10 (VPS
  fugue.toml has no [scoring] section — verified 2026-12-30) with boosts
  {dz:4, yt:2}: dz-r0 Gorillaz = (0.667+4)/10 + 0.3 = 0.7667 #1 — well
  clear of the best text-inflated variant (≈0.45). rrf_k/text_bridge_div
  stay untouched this round (non-goal below); re-run the sweep with the
  code's shape if those are ever tuned. The live probe happens in
  Step 4.5 after the image is up.

### Step 2 — pair-based matching (release v0.2.3)

`src/subsonic/relevance.rs` `field_score` rewrite:

1. Candidate pairs: every (query-token i, field-word j) with
   `sim ≥ floor`; pair score `sim × position_penalty^|i − j|`.
2. Consuming greedy assignment: pairs sorted by score desc; each query
   token and each field word consumed at most once.
3. Field score = assigned-pair sum, capped at `pair_cap_per_field`
   (3.0 ceiling unchanged — score scale stable).
4. Initialism: `token_similarity` (new `token_similarity_scoring` variant
   carrying the knobs) adds a letters-in-order subsequence rule:
   query token matches word at `fuzzy_mult` when the query's folded
   letters appear in order inside the word; gated by
   `initialism_min_chars` (default 2, integer ≥ 2).

New `[scoring]` knobs (both Option, validated like the existing (0,1]
family):
- `position_penalty: Option<f64>` default 0.85, bounded (0,1] (1.0
  disables position preference).
- `initialism_min_chars: Option<usize>` default 2, ≥ 2.

TDD gates (RED first, per the rules):
- `fbk` matches `fubuki` at the fuzzy_mult scale (0.9: 0.9 × subsequence
  1.0); `fb` (len 2, ≥ initialism_min_chars) matches; 1-char token does
  not initialism-match.
- Consuming: "feel feel" query vs "feel good inc" — second `feel` cannot
  reuse the same word; pairs go to distinct words.
- Position equal-pair-count arithmetic (corrected): `inc good feel` vs
  `feel good inc` = 1·penalty⁰ + 2·penalty² = 2.445 at 0.85 (the
  `good`↔`good` pair is positional), not 2.1675.
- Position: `feel good inc` vs `free to feel` scores BELOW the positional
  `feel good inc` vs `feel good inc` (decay on |i−j|=2).
- `position_penalty = 1.0` equal-pair-count check: query `inc good feel`
  vs field `feel good inc` (3 consuming pairs; `good`↔`good` is
  positional |i−j|=0, the other two |i−j|=2) scores exactly 3.0 when
  penalty = 1.0 and 1 + 2×0.85² = 2.445 at 0.85.
- Artist-card note: the `field_score` rewrite also shifts artist-card
  own-name scores for NON-first-word matches (query "calliope" vs name
  "Mori Calliope" scores 0.85× under position decay). Run the
  artist-card tests under the new math; they use first-word/zero-match
  fixtures so they should stay green.
- Regression guard: existing exact-match expectations unchanged
  (positional exact triples still score 3.0).

### Step 3 — inflation kills (same release)

- 3a `src/subsonic/relevance.rs` `text_score`: self-titled check becomes
  symmetric — fires when title tokens match album tokens positionally
  from the start OR album tokens match title tokens positionally from
  the start. RED test: title with paren-suffix on a clean album name
  ("Feel Good Inc (feat. Ether) (Remix)" on album
  "Feel Good Inc (feat. Ether)") gets album contribution 0.
- 3b `field_score` gains a per-call floor; `text_score` passes
  `artist_floor` for the artist field, `similarity_floor` for title/album.
  New knob `artist_floor: Option<f64>` default 0.85, bounded (0,1].
  RED tests (real OSA values): artist "Y.C Tha Code" rejects
  `good`↔`code` (0.25) and rejects `good`↔`god` (0.75 — dist-1, accepted
  by the 0.5 base floor, rejected by the 0.85 artist floor); accepts
  `eastwod`↔`eastwood` (0.875) and initialism matches (composed value:
  fuzzy_mult 0.9 × subsequence 1.0 = 0.9). Floor rule: floors gate the
  RAW pair similarity BEFORE fuzzy_mult; the discounted pair score is
  what enters the sum — add a gate asserting the composed 0.7875 typo
  pair still counts on the artist field (0.7875 ≥ artist_floor does NOT
  apply — the floor already passed on 0.875).

### Step 4 — release & deploy

1. Full `cargo test --bin fugue` green (re-derive the exact suite count
   from actual `cargo test` output at execution; static grep says ~89
   test fns at HEAD 0d7f7c8, cargo reported 88 passing).
2. Sweep simulation on the captured payloads with the new math AND the
   code's decay shape, at live defaults k=10/div=10 — expected: Gorillaz
   original #1; record the predicted top-8 in the commit body. Include
   the typo-acceptance case (`eastwod`-style) and a 2-char initialism
   case in the sweep before writing the tests (false-positive check for
   `initialism_min_chars = 2`).
3. `Cargo.toml` 0.2.2 → 0.2.3, new tag `v0.2.3-music.1` (NEVER reuse or
   force-move a pushed tag), push fork, docker build + push
   `ghcr.io/deadkper/fugue:v0.2.3-music.1`.
3b. Keep `fugue.toml` VPS-only (user decision 2026-12-30: the repo is
   public and the config is personal — no tracking). Apply the
   `search_boost` values (navidrome 5, fiesta-dz 4, fiesta-yt 2) by
   editing the VPS file and `docker restart fugue`. Ordering note: the
   OLD binary silently IGNORES unknown backend keys (BackendConfig has
   no deny_unknown_fields — verified), so editing first is safe; but the
   NEW binary also ignores typo'd keys silently — README bullet must
   document that hazard. Future knob changes follow the same edit +
   restart path.
4. stacks main: compose pin bump → commit → push → VPS
   `git fetch && git reset --hard origin/main && docker compose pull fugue
   && docker compose up -d fugue`.
5. Live probe (port 3016, session-token path): `feel good inc` top-1 =
   Gorillaz; page slicing exact; bad tokens error 40; **typo-acceptance**
   probe `clint eastwod` resolves to `Clint Eastwood` near top (spec
   acceptance #3 re-checked with boosts active).
6. User Feishin acceptance on `feel good inc`, `clint eastwood`, `roki`.

## Rollback

- Step 1: remove `search_boost` lines from the VPS fugue.toml, restart —
  only meaningful against the v0.2.3 binary.
- Steps 2/3: compose pin back to `v0.2.2-music.3`, `docker compose pull
  fugue && up -d`. Config knobs are Option — old fugue.toml stays parseable.

## Spec deltas (docs/specs/2026-12-29-fugue-search-ranking.md)

- `backends[].search_boost` joins the config table; boost applies to all
  backends (none-sorted included, as a flat `boost/rrf_k` additive term
  in the None branch, which is text-only today); 0 disables. README:
  backend-key typos are silently ignored (BackendConfig has no
  deny_unknown_fields); `[scoring]` typos ARE rejected at load
  (deny_unknown_fields) — scope the hazard bullet accordingly.
- **Correct the spec's own stale math**: the spec-paper fusion formula
  `weight_norm / (rrf_k + rank)` and its rank>0 worked-example rows are
  wrong vs the shipped binary (`rrf_scale/(1+rank)` with
  `rrf_scale = weight_norm/rrf_k` — models.rs). Rewrite the formula
  section and recompute the worked table (e.g. yt rank1 → 0.0167 + text;
  rank3 → 0.0083 + text; the `clint eastwod` acceptance conclusion
  survives).
- `[scoring]` gains `position_penalty`, `initialism_min_chars`,
  `artist_floor`. Spec/README must distinguish `position_penalty`
  (token-position decay inside text scoring) from the existing
  `proximity_decay` (same-artist run-adjacency decay in the merge) —
  same default 0.85, different layer.
- Matching-semantics section: per-token best-match replaced by
  consuming positional pair assignment (greedy consuming is an
  approximation, not optimal bipartite matching — owned in the spec);
  initialism subsequence rule added to the similarity contract; the
  composed pair score is FINAL — fuzzy_mult applies exactly once per
  pair (initialism pair = 0.9, typo pair = 0.875 × 0.9 = 0.7875), never
  double-discounted by the field layer.
- Wiki page `docs/wiki/wiki/music/fugue-ranked-search3-merges.md`
  updated after landing (files: relevance.rs, models.rs, config.rs,
  backend.rs, search.rs, main.rs) — INCLUDING the same stale-formula
  correction as the spec (the page's Scoring contract section documents
  the wrong `weight_norm/(rrf_k + rank)` shape today).
- README hazard bullet also covers: a none-only config (`search_sorted_by
  = "none"` everywhere) keeps the plain concatenation merge where
  `search_boost` silently no-ops — ranked merge engages only when ≥1
  backend declares relevance.

## Explicit non-goals

- No rrf_k/text_bridge_div changes this round (user wants small steps;
  revisit after observing search_boost + fixes on real usage).
- No ranked-artists-by-score change (artist cards keep own-name +
  inheritance; the floor change touches them, and the pair rewrite
  shifts own-name scores for non-first-word matches — see Step 2).
- No provider-rank-0 special bonus (rejected: search_boost +
  inflation fixes achieve the goal without a spec-level anchor rule).
