---
title: "Spotify test playlist — canonical test songs for the music stack"
type: procedure
topic: music
summary: "User's Spotify playlist is the source for every music-stack test song; never reuse or re-download the same song for a new test."
tags: [music, testing, spotify, procedure]
updated: 2026-12-30
claims:
  - id: spotify-playlist-source
    status: user-stated
    support: ["user instruction 2026-12-30"]
    text: >-
      For any music-stack test (search, download, RG tagging, overlay,
      playlist sync), pick songs from the user's Spotify playlist
      https://open.spotify.com/playlist/1hXbgaty4GpW5NlVhplNYc — test songs
      eventually contribute to the user's library migration, so nothing is
      wasted. Rule: if a test needs a NEW song, use a DIFFERENT song from
      the playlist — never delete and retry the same song. The playlist
      doubles as the migration source list.
---

## Test-song procedure

- Source: the user's Spotify playlist
  `https://open.spotify.com/playlist/1hXbgaty4GpW5NlVhplNYc`.
- Pick test songs from it (dz / yt equivalents via fugue search3).
- Never re-use a song that a previous test already touched: new test → new
  song from the list. Failed downloads are not retried with the same song.
- Every song downloaded in a test contributes to the final library
  migration, so tests double as migration work.
