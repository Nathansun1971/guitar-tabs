# Literature review: guitar tab transcription (Dec 2026)

Done by a research agent on 2026-12-14; numbers are from the papers, "unverified" where the agent couldn't confirm.

## The 3 things that matter most for us
1. **Basic Pitch was trained on GuitarSet** (random split by track, 648 train / 72 test; Basic Pitch paper, Table 1).
   So our Basic Pitch scores on GuitarSet are probably optimistic. Its reported GuitarSet note F1 is 79.0.
2. **Better listeners exist.** Note F1 on GuitarSet (onset within 50 ms):
   GAPS model 88.1, Riley et al. 87.3, TART 87.4 (all *zero-shot*, never trained on GuitarSet, but no public weights);
   YourMT3+ 91.4-91.7 (supervised, public weights). Basic Pitch ~78-79.
3. **Our stage 2 (76.5% on new player + new songs) is competitive**, but papers use different metrics, so compare carefully.

## Metrics papers use (they don't compare directly)
- Frame-level tab F1 (TabCNN, FretNet, Noise2Fret)
- Note-level tab F1: onset within 50 ms + pitch + string all right (TART)
- Per-note string/fret accuracy given correct notes (ours, MIDI-to-Tab, Fretting-Transformer)

## Stage 2 (notes -> string/fret)
- **Fretting-Transformer** (T5, 2025, arXiv 2506.14223): DadaGP 81.6%, beats A* 78.9, Guitar Pro 8 76.6. Uses capo/tuning conditioning (8x more training data). No code.
- **MIDI-to-Tab** (BART, 2024, arXiv 2408.05024): pretrained on ~27.6k DadaGP tabs, fine-tuned on GuitarSet+Riley: 73.6% vs Guitar Pro 62.3%. Fine-tuning +4 points. No code.
- **TART AudioFret** (2025/26, arXiv 2609.11904): adds per-note *audio timbre* features to stage 2: **+8 points** (69.2 vs 61.3 symbolic-only). Confirms the "same Hz but different string sounds different" idea.
- **Inhibition matrix** (github.com/cwitkowitz/guitar-transcription-with-inhibition, MIT): string/fret co-occurrence prior learned from DadaGP, usable as a DP cost.

## End-to-end audio -> tab
- TabCNN 2019 ~0.75 frame tab F1; FretNet 0.727 (code, MIT); **Noise2Fret** (2026, diffusion + playability losses) TF 0.845 (code, MIT, arXiv 2608.30854).
- TART end-to-end note-level tab F1 56.0 zero-shot (our end-to-end ~56%, but a different metric).

## Tricks that reliably help
1. Pretrain on lots of (synthetic or symbolic) data, then fine-tune on real. Biggest gains when real data is scarce.
2. **Capo / transposition augmentation** for stage 2.
3. Constrained decoding (mask impossible strings). We already do this.
4. Playability priors/losses (hand span, positional distance, co-occurrence).
5. Per-note audio timbre features in stage 2 (+8 points in TART).
6. Evaluation pitfalls: GuitarSet is in many models' training data; the same 30 songs recur across players; cross-dataset scores collapse (TabCNN trained on GuitarSet: 55 on EGDB).

## Datasets
- **DadaGP**: 26k Guitar Pro songs, by email (requested). **GOAT**: 5.9 h electric DI + tabs (requested).
- **SynthTab**: ~13k h synthesized, 2 TB, CC BY-NC 4.0.
- **Guitar-TECHS** (ICASSP 2025): 5+ h electric guitar, CC BY 4.0, open on Zenodo (records/14963133). **A test set no model trained on.**
- GAPS (14 h classical, no string labels), Riley FL jazz set (79 solos, ~4 h), EGDB, IDMT-SMT-Guitar.

## Ranked next steps (from the review)
1. Make stage 1 evaluation fair: note Basic Pitch saw GuitarSet; add a never-trained-on test set (Guitar-TECHS or my own recordings).
2. Try YourMT3+ and MuScriptor-small as the listener (largest expected end-to-end gain).
3. DadaGP: pretrain the string NN, fine-tune on GuitarSet; co-occurrence prior for the DP.
4. Capo augmentation + train stage 2 on Basic-Pitch-style noisy notes.
5. Per-note audio timbre features in stage 2.

Sources: Basic Pitch arXiv 2203.09893; YourMT3+ 2407.04822; GAPS 2408.08653; Riley et al. 2402.15258; TART 2609.11904;
Fretting-Transformer 2506.14223; MIDI-to-Tab 2408.05024; Noise2Fret 2608.30854; SynthTab 2309.09085; GOAT 2509.22655;
synthetic pretraining 2508.07987; Fretiq 2607.18303; MuScriptor github.com/muscriptor/muscriptor.
