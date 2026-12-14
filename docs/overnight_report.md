# Overnight report (2026-12-14)

Written by Claude while you slept. Details for each item are in `docs/journal.md` (the "overnight" entries);
the plan I worked from is `docs/night_plan.md`; the research review is `docs/literature.md`.

## TL;DR
- **Your week-1 idea works:** the same note sounds different on different strings, and we can hear it.
  "Timbre" (the overtone recipe of each note) lifts string picking from 76% to 87% on GuitarSet. Trained on GuitarSet
  alone it barely transferred to a new guitar; after adding Guitar-TECHS + EGDB (electric, 3 amp tones) it takes a
  never-heard guitar from 56.5% to 70.5%. More varied guitars = more general. Still opt-in (`--timbre`): see to-dos.
- **The DP got better:** fixed the Sweet Child bug (0/16 → 16/16), removed a cost that pushed notes too low,
  fixed lone notes landing on fret 15, and made it robust to ghost notes.
- **First test on data nobody trained on** (Guitar-TECHS: new player, new songs, electric guitar): scores drop a lot.
  Everything we built learned GuitarSet's 5 players. The data requests (DadaGP, GOAT) matter most now.
- **YourMT3+ is a much better listener:** F1 86.5% vs Basic Pitch 77.4% on audio it never trained on (Basic Pitch did).
- **Best full pipeline: YourMT3+ → DP × timbre = 73.7% end-to-end** (yesterday's best: 56%). `tools/best_pipeline.py`.
- **Demucs works:** on fake band mixes it brings Basic Pitch F1 from 65.9% back to 76.5% (clean guitar: 79.0%), and it does no harm on solo guitar (79.0 → 79.4), so `--separate` is safe on anything.

## Scoreboard (`python final_eval.py`)
GuitarSet players 00-04, strict: every number is a **new player AND new songs**. End-to-end = audio → Basic Pitch →
two-pass DP, % of all real notes heard and put on the right string+fret. Tab F1 also punishes fake notes.

| method | true notes | end-to-end (audio) | tab F1 (audio) |
|---|---|---|---|
| DP | 76.1% ± 6.1 | 53.1% ± 5.6 | 54.7% ± 4.8 |
| **DP × timbre** | **87.2% ± 2.9** | **64.0% ± 7.1** | **65.8% ± 5.4** |
| hybrid (NN + DP) | 77.7% ± 4.8 | 54.7% ± 4.1 | 56.3% ± 3.8 |
| hybrid × timbre | 81.7% ± 3.7 | 58.4% ± 4.3 | 60.1% ± 3.0 |
| light hybrid × timbre (NN weight 0.3) | 85.3% ± 3.5 | 62.1% ± 5.7 | 63.9% ± 4.0 |

Timbre = v2 (decay features). NN = hidden 128, dropout 0.4, capo copies + Basic Pitch's messy notes.
Once timbre is in, the NN only gets in the way: timbre already says what the NN was guessing (which string), and
says it from actual sound instead of from other players' habits.

Yesterday's best end-to-end was 56.1%, on a test that leaked songs. Caveat: every GuitarSet player used the same
guitar, which flatters timbre. On an unseen player/guitar (Guitar-TECHS P3 music), true notes:
DP 56.5% → DP × timbre trained on GuitarSet + Guitar-TECHS P1-P2: 67.6% → + EGDB (DI, Marshall, Mesa): **70.5%**.

### Best pipeline (`python tools/best_pipeline.py`, progression 3, new player AND new songs)
| listener | string picker | end-to-end | tab F1 |
|---|---|---|---|
| Basic Pitch | DP | 52.1% | 53.5% |
| Basic Pitch | DP × timbre | 60.7% | 62.3% |
| YourMT3+ | DP | 65.5% | 65.5% |
| **YourMT3+** | **DP × timbre** | **73.7%** | **73.7%** |

## What changed in the app (`tab.py`)
- New default costs: high-fret penalty, no height push, first-note cost, low-fret tie-break.
- Two-pass DP: quiet notes can't drag the hand somewhere else.
- New options: `--listener ymt3` (YourMT3+), `--timbre` (hear the string), `--nn` (string NN). All opt-in until they
  win on real YouTube audio.

## Later in the night
- **YourMT3+ is worse on amped electric guitar** (Guitar-TECHS: F1 54% vs Basic Pitch 69%; it never hears 28% of
  notes). Merging both listeners never beat the better one. Rule: acoustic → `--listener ymt3` (+9 F1); electric: about even on EGDB, Basic Pitch far better on Guitar-TECHS.
- **Timbre v2 (decay features):** timbre used to wreck open strings (Happy Birthday's open B went to G fret 4).
  Measuring how each overtone fades fixed most of it (open strings 86.8 → 91.4%) and briefly fixed Happy Birthday,
  but the final (EGDB-trained) model moves Happy Birthday to frets 5-8 again. Unlabeled clips can't settle it.
- **The NN, bigger + lighter:** hidden 128, dropout 0.4, weight 0.3 → hybrid 79.5% vs DP 76.1% (strict). But on top
  of timbre it only hurts (scoreboard), so the recommended picker is DP × timbre.
- **EGDB** (electric, 5 amp tones) downloaded. Its string labels are partly broken; I kept the 136/240 clips whose
  strings are certain. Plain DP on them: 73.3%. Training timbre on its distorted Mesa tone helped most on another
  distorted tone it never heard (Plexi: 49.7 → 54.4%); a 4th clean-ish tone added nothing.

- **YouTube-quality proxy** (GuitarSet degraded with phone EQ + echo + compression + 64k AAC): timbre still helps
  (DP 75.9% → 84.4%), YourMT3+ still leads Basic Pitch (F1 82.5 vs 72.8), full pipeline on player 00: 74.9%.
  For acoustic YouTube covers the evidence says `--listener ymt3 --timbre`; your own recordings should confirm it.

## What didn't work (and why that's useful)
- Boosting open strings by hand before the DP: lower accuracy at every boost size. Features beat fudge factors.
- Merging YourMT3+ and Basic Pitch notes: extra notes = as many fakes as real ones.
- Rules to remove ghost notes (yesterday): delete as many real notes as fakes.
- Per-recording timbre normalization: hurt on both datasets.
- REACH=1: great on Guitar-TECHS, worse on GuitarSet. That's a player-style difference, not a fix.

## Your to-dos
- **Most useful thing you can do:** record ~10 short clips (phone, 20-40 s) of yourself playing tabs you know
  exactly (Happy Birthday, a riff, a chord progression), and write down the tab. Timbre scores better on every
  labeled dataset but keeps changing its mind on our 2 YouTube clips, and without labels for audio like that
  we can't tell which version is right. Same clips = the test set for the video idea later.
- Check email for DadaGP / GOAT replies.
- Read the scoreboard and the journal's overnight section; the "still fuzzy on" list in `docs/progress.md` grew.

## Last experiment: is your video idea worth building? (`tools/video_oracle.py`)
If a camera told the DP roughly where the hand is (the player's average fret over 2 s), the plain DP would go
76.7% → **91.7%** on GuitarSet and 56.5% → **72.9%** on a new guitar. That's a ceiling (perfect camera), but it's a
bigger lever than timbre, and it targets exactly the errors that remain. With realistic tracking error of ±2 frets
it still gets 86.2% / 68.2% (mean of 5 random draws); at ±4 frets the gain mostly disappears. **Target for the video work: know where the
hand is within ~2 frets.** And it stacks with timbre: on the new guitar, timbre 70.9% → timbre + video(±2) 76.1%.
Strong case for Phase 2.75.

## Re-run tonight's numbers
```
python final_eval.py                 # string-picker scoreboard (GuitarSet, strict)
python tools/best_pipeline.py        # listener x picker, end-to-end
python audio_eval.py compare         # Basic Pitch vs YourMT3+ (GuitarSet progression 3)
python audio_eval.py techs           # both listeners on Guitar-TECHS (electric)
python tools/egdb_timbre.py mesa     # timbre trained on more guitars, tested on unseen amps/guitar
python tools/degrade_test.py         # YouTube-like audio proxy
python tools/demucs_test.py          # Demucs on fake band mixes
python tools/video_oracle.py         # how much a hand-position hint (video) could help
```
(Use `.venv/bin/python`. YourMT3+ / Demucs runs need their own venvs under `third_party/`.)

## Where it still fails
On a never-heard guitar the best picker is 70.9% right; most misses are one string off and *lower* on the neck than
the player. That's playing style, which is exactly what your video idea (hand position on the neck) would supply.
