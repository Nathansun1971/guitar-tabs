# Overnight report (2026-12-14)

Written by Claude while you slept. Details for each item are in `docs/journal.md` (the "overnight" entries);
the plan I worked from is `docs/night_plan.md`; the research review is `docs/literature.md`.

## TL;DR
- **Your week-1 idea works:** the same note sounds different on different strings, and we can hear it.
  "Timbre" (the overtone recipe of each note) lifts string picking a lot on GuitarSet. But it learned GuitarSet's one
  guitar, so on a new guitar it's only a small gain. It needs training audio from many guitars (GOAT will help).
- **The DP got better:** fixed the Sweet Child bug (0/16 → 16/16), removed a cost that pushed notes too low,
  fixed lone notes landing on fret 15, and made it robust to ghost notes.
- **First test on data nobody trained on** (Guitar-TECHS: new player, new songs, electric guitar): scores drop a lot.
  Everything we built learned GuitarSet's 5 players. The data requests (DadaGP, GOAT) matter most now.
- **YourMT3+** (the better listener): see the scoreboard below.

## Scoreboard
(filled in at the end of the night)

## What changed in the app (`tab.py`)
- New default costs: high-fret penalty, no height push, first-note cost, low-fret tie-break.
- Two-pass DP: quiet notes can't drag the hand somewhere else.
- New options: `--listener ymt3` (YourMT3+), `--timbre` (hear the string), `--nn` (string NN). All opt-in until they
  win on real YouTube audio.

## What didn't work (and why that's useful)
- Rules to remove ghost notes (yesterday): delete as many real notes as fakes.
- Per-recording timbre normalization: hurt on both datasets.
- REACH=1: great on Guitar-TECHS, worse on GuitarSet. That's a player-style difference, not a fix.

## Your to-dos
- Check email for DadaGP / GOAT replies.
- Read the scoreboard and the journal's overnight section; the "still fuzzy on" list in `docs/progress.md` grew.
