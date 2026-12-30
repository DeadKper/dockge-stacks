---
title: Spotify-as-ranking-engine design decisions 2026-12-30
type: raw-source
source: design loop session 2026-12-30 + handoff.md edit
collected: 2026-12-30
sha256: 4cbcb771d7ddc343aa33977906af90a78c03b0c44cd5280dca116bc92a884702
---

Music stack design decisions 2026-12-30 (spotify-as-ranking-engine design loop): D1 Spotify joins fugue as a rank-only metadata oracle backend — it contributes search ranks to the ranked merge (trust/boost knobs in fugue.toml, high default) and NEVER downloads or surfaces playable entries; audio comes from the fiesta backends/navidrome. D2 No gating of unmatched results — rejected soft gate and hard gate; spotify boost is just a weight, unmatched entries surface via existing text scoring (user: "no soft gate, just knobs"). D3 Trust tiers: navidrome + deezer high trust, yt low trust (covered purely by per-backend weights, no second-pass querying). D4 Spotify Web API direct audio ripping was investigated and REJECTED: active Spotify ban wave since the Anna's Archive 86M-track dump (Dec 2025, account disabling confirmed), librespot/zotify broken since 2026-03 (MercuryException 403, still open 2026-08). D5 Tidal+Qobuz fiesta backends parked in handoff.md section 4 as future work.
