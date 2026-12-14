# Overnight plan (2026-12-14), executed by Claude while Nathan sleeps

Rule for every experiment: strict test (new player AND new songs) or an unseen dataset (Guitar-TECHS). Never touch GuitarSet player 05.

1. Capo augmentation for the string NN: does it help on new songs?
2. Training the string NN on Basic Pitch's messy notes: does it help end-to-end?
3. YourMT3+ vs Basic Pitch on GuitarSet progression 3 (fair split).
4. YourMT3+ vs Basic Pitch on Guitar-TECHS (nobody trained on it).
5. If YourMT3+ wins: add it to tab.py as a listener option.
6. Combine whatever won in 1-2 and retrain the saved model.
7. NN size / dropout / epochs sweep (it overfits: train 93%).
8. Transformer encoder instead of BiLSTM.
9. "High fret" penalty feature in the DP (the Sweet Child 0/16 regression).
10. Re-tune DP weights + W_NN for the hybrid on the strict split.
11. Download Guitar-TECHS single notes/chords (string-labelled, players 1-2) as extra test/train data.
12. Per-note audio timbre features for string choice (research says +8 points).
13. Note-level tab F1 metric (onset + pitch + string), so we can compare with papers.
14. Error analysis: which notes does the best system still get wrong, and why?
15. Run the best full pipeline on our YouTube clips and look at the tabs.
16. Speed check: how long does a 3-minute song take end-to-end?
17. Update README results table.
18. Update journal + progress log with what each experiment taught.
19. Update CLAUDE.md Status + next steps.
20. Commit and push after each finished step.

## How it went (03:05)
1. Done: capo copies help the NN alone (70.9 → 74.5), mixed per player.
2. Done: messy-note training +1.3 end-to-end for the hybrid.
3. Done: **YourMT3+ wins** on acoustic (F1 86.5 vs 77.4).
4. Done: YourMT3+ **loses** on Guitar-TECHS electric (54 vs 69); about even on EGDB (added later).
5. Done: `tab.py --listener ymt3`, and `--best`.
6. Partly: the NN recipe got better, but the NN no longer helps on top of timbre, so I didn't re-save it.
7. Done: hidden 128 + dropout 0.4 + weight 0.3 is the best NN (hybrid 79.5% vs DP 76.1%).
8. Skipped: a Transformer on 5 players' data would overfit worse than the BiLSTM; revisit with DadaGP.
9. Done: high-fret penalty (Sweet Child 0/16 → 16/16) + other DP fixes from error analysis.
10. Done: re-learned DP weights (kept the old ones: Sweet Child regressed); timbre weight sweep (1 is best).
11. Done: Guitar-TECHS P1-P2 single notes + scales; EGDB (added) with 5 amp tones.
12. Done: **timbre** (+11 on GuitarSet, +14 on a new guitar with varied training data), v2 decay features.
13. Done: tab F1 in audio_eval / final_eval / best_pipeline.
14. Done: 90% of errors one string off, 79% too low → removed the height cost. Open-string errors → decay features.
15. Done: clips checked after every change; timbre flips them between versions → opt-in.
16. Done: 536 s song in 39 s with Basic Pitch; YourMT3+ ~1-4 s per second of audio.
17-20. Done: README, journal, progress, CLAUDE.md, overnight report; committed and pushed after each step.
Extra (not planned): Demucs measured with fake band mixes; YouTube-proxy degraded-audio tests; listener merge (failed).
