---
title: Ranking simulations need the real OSA Damerau, not difflib
type: gotcha
topic: music
summary: Offline ranking simulations must replicate relevance.rs's OSA Damerau exactly; difflib.SequenceMatcher gave good↔code = 0.75 vs the real 0.25 and sent the artist-floor diagnosis down a wrong path.
tags: [fugue, ranking, simulation, gotcha]
updated: 2026-12-30
---

# Ranking simulations need the real OSA Damerau

While debugging the `feel good inc` rank anatomy (2026-12-30), the offline
simulation used `difflib.SequenceMatcher` as the similarity function. It
scored `good`↔`code` at 0.75; the real OSA Damerau in
`fugue/src/subsonic/relevance.rs` scores it 0.25 (distance 3, max length 4).
The wrong value made a text-scoring path look like the culprit and motivated
an artist-floor design from a phantom case.

## Rule

Any offline simulation that ranks like fugue must replicate, exactly:

- `fold` = `dedup::matcher::artist_key` (case/accent folding, `&` → " and ")
- `damerau_ratio = 1 − dist/max_len` (OSA, restricted transposition)
- the merge's decay shape: `rrf_scale/(1 + rank)` with
  `rrf_scale = (weight_norm + search_boost)/rrf_k` — NOT the spec-paper
  `weight_norm/(rrf_k + rank)`, which was never implemented
- consuming positional pair assignment with `position_penalty`

## Verified values (OSA)

- `good`↔`code` = 0.25 (dist 3)
- `good`↔`god` = 0.75 (dist 1)
- `good`↔`goat` = 0.5 (dist 2)
- `eastwod`↔`eastwood` = 0.875 (dist 1/8) — but also a letters-in-order
  subsequence, so the initialism rule (0.9) takes precedence

## Reference

- Sweep script + live payloads persisted at `docs/wiki/raw/music/`
  (`sweep_new.py.txt.orig`, `dzraw.json`, `ytraw.json`).
- Source: `fugue/src/subsonic/relevance.rs` at v0.2.3.
