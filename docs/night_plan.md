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
