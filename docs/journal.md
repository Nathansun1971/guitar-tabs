# Learning Journal

Concepts and processes, in the order we hit them. Newest session at the bottom.

---

## 2026-12-02: Setup + first Basic Pitch run

### Virtual environments (venv)
- A venv is a folder (`.venv/`) with its own Python and its own packages, isolated from Anaconda and other projects.
- **Activating** (`source .venv/bin/activate`) puts `.venv/bin` at the front of `PATH`. `PATH` is the list of folders the shell searches for commands, first match wins, so `python`/`pip` now mean the venv's.
- It only applies to that terminal window. `deactivate` turns it off. `which python` shows which one you're really using.
- `(base)` is Anaconda's own environment. Run `conda deactivate` before activating `.venv` so they don't stack.
- `.venv/` is never committed. The repo stores the *recipe* (`requirements.txt`) and each machine builds its own venv from it.

```
 PATH before: [ anaconda/bin, /usr/bin, ... ]           -> python = Anaconda's
 PATH after:  [ guitar-tabs/.venv/bin, anaconda/bin, ...] -> python = venv's
```

### Git + GitHub
- `git add` stages changes, `git commit` saves a snapshot locally, `git push` uploads it to GitHub.
- `gh repo create <name> --source=. --push` creates the GitHub repo, adds it as the `origin` remote, and pushes, all in one step.
- `.gitignore` lists what git should never track: `.venv/` (huge, rebuildable) and `audio/` (huge, and the audio isn't ours to republish).
- Public repo means everything ever committed is visible, including history.

### Terminal gotchas
- `!` in front of a command runs it from the Claude Code prompt. Interactive things like password prompts need a real terminal tab.
- A `subsh>` prompt means zsh saw an unclosed `(` and is waiting. Press **Ctrl+C** to escape.
- Quote URLs (`"https://...&t=33s"`), because `&` means something special to the shell.

### Getting audio
- `yt-dlp -x --audio-format wav -o "audio/input/full.%(ext)s" "URL"` downloads a video's audio.
- `ffmpeg -ss <start_sec> -t <length_sec> -i in.wav out.wav` cuts a clip. `ffprobe` reports how long a file is.

### Basic Pitch (pipeline step 3: audio -> notes)
- A small neural net from Spotify. It turns audio into a **spectrogram** (a picture of loudness per frequency over time), then predicts for each tiny time slice:
  - **onset**: does a note start here?
  - **frame**: is a note sounding here?
  - **contour**: fine pitch (bends, vibrato)
- Post-processing turns those into notes: start time, end time, pitch, velocity (loudness).
- It's **polyphonic** (catches chords) and **instrument-agnostic** (not guitar-specific).
- CLI: `basic-pitch [flags] <output_dir> <audio_files>`. Useful flags: `--save-midi`, `--save-note-events` (CSV), `--sonify-midi` (plays back what it heard).

### MIDI note numbers
- Every note is an integer, one semitone (= one fret) per step. +12 = one octave.
- `60 = C4` (middle C). Note name = `NAMES[n % 12]`, octave = `n // 12 - 1`.
- Standard tuning open strings: **E2=40, A2=45, D3=50, G3=55, B3=59, E4=64**.
- **fret = midi_note - open_string_midi**, valid if 0 <= fret <= ~20.

### First result: Happy Birthday clip
- Basic Pitch got the melody note-for-note (key of C): `G G A G C B | G G A G D C | G G G' E C B A | F F E C D C`, then a final C chord.
- 3 junk notes (G5, G6, D#6): very high and quiet (velocity ~42-45 vs ~90+ for real notes). These are **overtones**, the higher frequencies a string rings at on top of its main note.
- First cleanup rule idea: drop low-velocity notes and notes outside guitar range.

### The key insight: pitch tells you WHAT, not WHERE
- G3 (MIDI 55) can be played at open G, D-string fret 5, A-string fret 10, or low-E fret 15. They're the same frequency, so Basic Pitch can't tell which.
- (Tone differs slightly between strings. TabCNN-style models try to learn that from audio. Hard, and a Phase 4 stretch.)
- So position has to be inferred from **context**: give each choice a cost (fret jumps, string skips, impossible stretches), then find the lowest-cost sequence over the whole song. That's **dynamic programming / Viterbi**, Phase 2, and the original core of this project.

### tab.py v1: every possible position for each note
- `load_notes()` reads Basic Pitch's CSV into a sorted list of `(start_time, midi)`.
- `positions(midi)` loops over the 6 open strings: `fret = midi - open_note`, kept only if `0 <= fret <= 20`.
- `enumerate(list)` gives `(index, value)` pairs, which is how we know which string we're on.
- An `assert` line is a tiny self-test: if `positions(55)` ever stops returning the 4 G3 spots, the script crashes loudly instead of quietly giving wrong tabs.
- Free bonus: the overtone junk (G6, D#6) returns `[]`, because it's too high to play anywhere, so out-of-range notes are easy to filter.
- **Why DP:** most notes have 4-5 possible spots. 22 melody notes x ~4 options = 4^22, about 17 trillion possible tabs. Trying them all is impossible, and DP finds the best one without checking every combination.

### tab.py v2: first real tab (naive rule)
- **Velocity filter:** `load_notes` drops notes with velocity < 60. Overtones are quiet (~42-45), real notes are loud (~90+). It's a fixed cutoff, so a softly played real note could get dropped on other recordings.
- **`pick_lowest`:** for each note, choose the option with the smallest fret. `min(options, key=lambda p: p[1])` means "smallest by the 2nd item (the fret)". It doesn't look at neighbouring notes, which is what DP will fix.
- **`render`:** builds 6 text lines, high e on top (tab is drawn upside down from how the strings sit physically). For each note, the line for its string gets the fret number and every other line gets dashes of the same width, so columns stay aligned.
- **Result on Happy Birthday:** a playable open-position tab: melody on the G/B/e strings plus the final C chord. For an easy song low frets ≈ the best choice, so the naive rule looks great here. It will fail on songs higher up the neck (it never chooses fret 7 over fret 2 even if your hand is already at fret 7).
- Known shortcut: strummed chords show as separate columns because each note gets its own column.

### Phase 2 start: the DP (Viterbi)
- **Problem:** pick one (string, fret) per note so the total effort over the whole song is smallest. Brute force is options^notes (4^22 ≈ 17 trillion). DP is notes × options² (≈ 350).
- **Core rule:** `best(spot) = min over previous spots of [best(previous) + move_cost(previous, spot)]`. Walk left to right keeping only the best way to reach each spot plus where it came from, then trace the arrows back from the cheapest final spot.
- **Greedy vs DP:** greedy picks the best *next* note and can paint itself into a corner. DP considers the whole sequence, so it'll accept a slightly worse start for a smoother overall path.
- It's an **algorithm, not a learned model**: guaranteed optimal *for the cost function you give it*.
- **First attempt (cost = fret distance only) played Happy Birthday at the 10th fret.** It did exactly what we asked; we asked the wrong thing:
  - open strings were treated like "hand at fret 0", when they really need no fretting hand at all
  - nothing preferred low positions
- **Cost v2:** `1.0*jump (0 if either note is open) + 0.5*strings_crossed + 0.3*fret_height`. Now the DP matches the naive tab on Happy Birthday, which is expected since the easy low-position version really is best for this song.
- **Lesson: the DP is only as smart as the cost function.** The weights are hand-picked guesses, to be tuned later by comparing against real tabs.
- Guitar concept: **positions**. The hand parks around a spot covering ~4 frets across all strings. Moves inside the box are cheap; shifting the box (fret jump) is the expensive move.
- Timbre: the same pitch on different strings has a different overtone balance (thick strings are stiffer, so their overtones run slightly sharp = **inharmonicity**). It's capturable on clean audio, but mics and rooms shift it (**domain shift**). Full Viterbi can combine both: playability cost + audio evidence about the string. Phase 4.

### Test 2: Sweet Child O' Mine intro (a riff played high up the neck)
- Real players play it at frets 12-15: `D12 B15 G14 G12 e15 G14 e14 G14`.
- **Naive rule failed as expected:** it bounced between fret 3 and fret 15 every other note (G5 and F#5 only exist high on the e string, so lowest-fret drags everything else down to the bottom).
- **DP on a clean, typed-in riff** got close to the human version (`D12 e10 B10 G12 e15 G14 e14 G14`) and scored *cheaper* than the real tab under our cost. So the cost function is missing something humans care about: **hand span**. Frets 10 to 15 means a 6-fret stretch inside one hand position, which is uncomfortable. The cost only compares neighbouring notes, never the whole hand window.
- **DP on the real audio was messier**, for two reasons:
  1. **Noisy input.** Ringing notes get re-detected, and stray junk notes appear. The DP faithfully places garbage.
  2. **Open-string loophole.** Our rule "jump = 0 if either note is open" lets a junk open-string note *teleport* the hand for free (fret 15 → open → fret 3 costs no jump). Really the hand stays where it was during an open note.
- Lesson: **test on clean input first** to check the algorithm/cost, then on real input to find pipeline problems. Separate the two kinds of failure.

### viz.py: seeing what the DP does
- `python viz.py` writes `viz.html` (open it in a browser). For each test clip it plots naive vs DP vs real tab: x = note order, y = fret, and the line = the hand's path. Flat is good; spikes are jumps. Gray dots = every possible spot (the DP's options grid).
- "frets moved" = total fret distance between fretted notes (open strings skipped, since they don't move the hand).
- `viz.html` is generated, so it's gitignored. Rerun `viz.py` after every change to see the effect.

### Search vs learning (where ML fits)
- The DP is a **search algorithm**, not ML: fixed costs in, the guaranteed-cheapest path out. It learns nothing.
- What *can* be learned is the cost. Three levels:
  1. **Learn the weights** of our formula from human tabs (structured perceptron: run the DP, and where it disagrees with the human, make the human's choice cheaper and the DP's choice pricier; repeat).
  2. **NN as the cost function**, with the DP still finding the best path (neural scoring + Viterbi decoding, like classic speech recognition).
  3. **End-to-end NN from audio to tab** (TabCNN).
- Learning only tunes the **features** you give it. If "hand span" isn't in the formula, no weight can fix span problems. So get the features (and the DP's state) right first, then learn the numbers.
- **TabCNN** (Wiggins & Kim, 2019): input is a short window (~0.2s) of a CQT spectrogram (a log-frequency spectrogram whose bins line up with musical notes). A small CNN outputs **6 predictions per time frame, one per string**, each choosing "not played" or fret 0-19. It's trained on GuitarSet, which was recorded with a pickup that hears each string separately, so per-string labels exist. It uses timbre implicitly, but each frame is predicted independently, with no playability/planning across time.

### One command: YouTube link -> tab
- `python tab.py "<youtube url>" --start 0 --length 15` (also accepts a local audio file or a Basic Pitch .csv).
- Steps inside: `get_audio` (yt-dlp download, reused if already there, then an ffmpeg cut) -> `transcribe` (Basic Pitch's Python `predict()`, same velocity filter as the CSV path) -> `positions` -> `best_path` (DP) -> `render`, 32 notes per line.
- **argparse** turns command-line words into `args.source`, `args.start` and `args.length`, and gives `--help` for free.
- **subprocess.run([...])** runs other programs (yt-dlp, ffmpeg) from Python. Passing a list (not one string) means the URL can't be misread as shell commands.
- Basic Pitch's Python API gives amplitude 0-1. The CSV's velocity is just amplitude x 127, so the same cutoff of 60 applies.
- The `WARNING:root:... not installed` lines on startup are harmless (other model formats we don't use).

### Fix 1: the DP tracks hand position (no more open-string teleport)
- **Bug:** cost v2 only compared each note to the previous note, and said "jump = 0 if either is open". So `fret 15 -> open string -> fret 3` cost 0 jump: the open note "teleported" the hand from 15 to 3 for free. Really, during an open note your hand is still hovering at 15, so getting to 3 is a 12-fret move.
- **Fix: richer DP state.** Before, the state was just "which spot". Now it's **(spot, hand position)**, where hand = fret of the last *fretted* note. An open string leaves the hand where it was; a fretted note moves it. `step_cost` returns both the cost and the new hand position.
- Why the state had to change: the same spot (say open G) can be reached with the hand at fret 2 *or* at fret 14, and those lead to very different futures. The DP must keep both versions apart, or it can't price the next move correctly. **Choosing the state = deciding what the DP has to remember.**
- Cost of the fix: up to ~21 hand positions per spot, so more states. Still tiny for a computer.
- **Result:** the real-audio Sweet Child riff went from 123 to 113 frets moved, a small gain. The remaining jumps aren't teleports. The height tax (0.3/fret) is now about as strong as the jump cost, so the DP sometimes drops to frets 3-5 for a few notes to save "height", then climbs back. That's a weights problem plus missing hand span, which is fix 2.
- Lesson: fix one thing, **measure**, then find the next biggest problem. Don't assume a fix did what you hoped.

### Evaluation on GuitarSet (the real scoreboard)
- **Why:** 3 test songs is too few, and we could overfit the cost to them. Also "frets moved" isn't the goal (the DP moved less than the real guitarist on Sweet Child but was wrong). The real question: **% of notes placed on the same string+fret as a real guitarist.**
- **GuitarSet:** 360 recordings (6 players, 5 styles, "comp" = chords/accompaniment and "solo" = lead lines). A hexaphonic pickup recorded each string separately, so every note has its true string. The labels are `.jams` files (JSON), one `note_midi` list per string. Downloaded to `data/` (gitignored).
- **We only need the labels, not the audio:** feed the true notes to our DP, compare its strings/frets to the human's. This tests the *fret-assignment* part on its own, separate from Basic Pitch's errors.
- **Dev/test split:** players 00-04 = dev (look at it freely while improving), player 05 = test (`python eval.py --test`, only for final numbers). Same as a train/test split in ML. Tuning on the test set makes its number meaningless.
- **First results (dev, 53,761 notes):**
  - naive 46.7% (solo 32.5%, comp 52.0%)
  - DP 52.4% (solo 36.4%, comp 58.4%)
- **What that tells us:**
  - The DP beats naive, but only by about 6 points. Our hand-picked cost is far from how real players think.
  - **Solos score much worse:** lead lines are played higher up the neck, and our 0.3/fret height tax pushes notes down.
  - Comp has chords, and our DP doesn't yet know that simultaneous notes must be on *different* strings, so some of its chord picks are physically impossible.
- This number is now the judge for every change.

### Experiment: tuning the weights on the dev set
- Pulled the weights out as named constants (`W_JUMP`, `W_STRING`, `W_HEIGHT`) at the top of `tab.py`.
- **Height sweep** (string = 0.5): 0.3 → 52.4%, 0.2 → 55.8%, 0.1 → 60.6%, **0.05 → 63.9%**, 0.0 → 63.2%. The old height tax was 6x too strong: real players happily play up the neck. A *tiny* tax still beats none, as a tie-breaker toward lower positions.
- **String sweep** (height = 0.05): 0 → 64.3%, **0.25 → 64.6%**, 0.5 → 63.9%, 1.0 → 61.9%, 2.0 → 57.4%. Crossing strings barely matters to real players, and punishing it hard hurts a lot (your beginner intuition is real, but these are experienced players).
- **New dev score: 64.6%** (solo 44.0%, comp 72.3%), up from 52.4%. Sweet Child real audio: 113 → 87 frets moved. Clean riff matches the real tab on 10/16 notes.
- This is **grid search**: try values, keep the best. It's the crude version of what Phase 2.5's learning will do automatically. Done on dev only, and the test set stays untouched.
- **Weights alone are plateauing** (solo stuck around 44%). Per the "features before weights" rule, the next gains need new features: chords (notes at the same time on different strings) and hand span.
- Side effect: Happy Birthday's final strummed C chord now comes out as an odd shape, because the DP doesn't treat the chord's notes as one hand shape. That's the chord feature again.

### Chords: one hand shape per group of simultaneous notes
- **Problem:** the DP treated a strummed chord as separate notes in a row, so it could put two notes that sound *together* on the same string (impossible), and it ignored how wide the hand had to stretch.
- **Grouping:** notes starting within `CHORD_WINDOW` (50 ms) of each other are one group.
- **Shapes:** for a group, `shapes()` lists every way to place all its notes with **one note per string** and all fretted notes within `MAX_SPAN` (4 frets). It's built recursively, skipping any branch that reuses a string or stretches too far (**pruning**), so we never generate the huge list of impossible combos. A single note's shapes = its normal positions, so single notes behave exactly as before.
- **The DP is unchanged in spirit:** each step's options are now shapes instead of spots. Hand position = lowest fretted fret of the shape (where your index finger sits). New feature: **span cost** (`W_SPAN` per fret between the lowest and highest finger).
- If a group has no playable shape (e.g. two notes that both only fit on one string), it's split back into single notes.
- **Tuning on dev:** chord window 0.05 (0.02 too tight), max span 4 (3-5 all similar), span weight 1.0 (0 → 67.7%, 1.0 → 71.3%, 4.0 → 68.6%).
- **Result: dev 71.3% (comp 81.6%, solo 43.9%)**, up from 64.6%. Happy Birthday's final chord is now a proper open C shape in one column. Sweet Child (real audio) now sits in the real 12-15 position. Its "frets moved" went up (87 → 98), which is a reminder that frets moved isn't the goal; matching real players is.
- Solos haven't moved (~44%). Single-note lines are where audio-only is weakest, which is exactly what video should help with.

### Phase 2.5: learning the weights (`tune.py`)
- **Three-way split** (like ML): train = players 00-03 (the learner sees these), val = player 04 (checks the learned weights generalize), test = player 05 (untouched until the very end).
- **Refactor:** cost = **features × weights**. `step_features` returns `(jump, strings, height, span)`, and the cost is their weighted sum. That's the form any learning method needs.
- **Attempt 1: structured perceptron. It failed** (val 66.8% → 57%). It tries to make the human's path the *cheapest* path, then nudges weights wherever the DP disagrees. Diagnosis by comparing average features per note:
  - DP path: jump 0.70, strings 0.78, height 4.51, span 0.46
  - human path: jump 1.02, strings 0.73, height 5.86, span 0.53
  - **Real players jump more, play higher and stretch wider than our DP.** By our effort features, the human's path is *more* work, so no positive weights can make it the cheapest. The perceptron chased an impossible target and shrank the weights into nonsense.
  - Lesson: a learning method's assumptions matter. The perceptron assumes the right answer is reachable with your features. Ours isn't.
- **Attempt 2: coordinate descent on accuracy.** Nudge one weight at a time (x0, 0.5, 0.8, 1.25, 2) and keep it if train accuracy rises. That directly optimizes the number we care about, with no assumption about cheapest paths. Result: jump 1.25, strings 0.31, height 0.04, span 1.0. **Val 66.8% → 67.7%, and it converged after one round.** Dev overall: 71.8% (solo 45.3%, comp 81.7%).
- **Big conclusion: the 4 weights are basically maxed out.** Learning confirms that **the features are the bottleneck**, not the numbers. Humans pick positions for reasons our features can't see (tone, scale "boxes", where the next phrase lives, staying on one string for a run). More gains need *new information*: better features, or video.

### Hand reach window (your idea): positions, not single frets
- **Idea:** where the index finger sits defines a window of frets the other fingers can reach without moving the hand. Notes inside the window cost no hand move; notes outside slide the hand just far enough (down so the index lands on the note, or up so the top finger reaches it). Hand placement matters more than finger length, so the window size `REACH` is a setting.
- **The flaw it fixed:** the old "jump" was the change in the lowest fret, so fret 5 → fret 7 counted as a 2-fret hand move even though a different finger just presses it.
- **Sanity check:** `REACH=0` reproduces the old model exactly (71.8%). Always good to see a new feature contain the old behaviour as a special case.
- **Tuning on dev:** REACH 0 → 71.8%, 1 → 72.8%, **2 → 73.9%**, 3 → 72.2%, 4 → 70.8%, 5 → 69.0%. Re-learning the weights for the new feature (`tune.py learn`) gave jump 1.95, strings 0.39 → **dev 75.0% (solo 53.3%, comp 83.2%)**. Solos went 45% → 53%, the biggest jump yet.
- Why 2 and not 3 (one finger per fret)? Probably because many players shift with their hand rather than stretching, especially on acoustic. It's an average over 5 players.
- **Regression:** the typed-in Sweet Child riff went from 10/16 to **0/16** matching. The DP now plays it 5 frets higher on lower strings (frets 17-20). The real 12-15 fingering spans 4 frets, which with REACH=2 "needs" hand moves, and the tiny height tax (0.04) doesn't say that frets 17+ are awkward (on an acoustic the body is in the way).
  - Lesson: **an aggregate score can go up while a specific case gets worse.** Keep showcase examples as regression tests next to the big metric.
  - Next feature idea: a **"high fret" penalty** that only kicks in above ~12-15, instead of a gentle linear height tax.
- Gotcha: Python caches compiled files in `__pycache__/`. Edits made within the same second that keep the file size identical can make it load the stale version. Deleting `__pycache__` fixes it.

### Fretboard map: `docs/fretboard.html`
- Open it in a browser. Every spot from open to fret 20, colored by how many places that pitch can be played (1-5). Click a note to light up every spot with the same pitch (same Hz) and see the fret spread.
- Pattern: the same pitch moves **5 frets up for each string you go down** (4 frets across the G→B pair, because B is tuned only 4 semitones above G). That makes a diagonal staircase across the neck.
- Very low and very high notes have only 1-2 places (no ambiguity); the middle of the range has 4-5 (where the DP's choice matters most).

### Cross-validation by player (`python tune.py cv`)
- **Leave-one-player-out:** for each of the 5 dev players, learn the weights on the other 4 and score the held-out one. Rotate. This gives 5 honest scores instead of 1.
- **Results:**
  - per player, current weights: 00 85.9%, 01 73.0%, 02 68.9%, 03 74.1%, 04 69.8%
  - "current weights" mean 74.3% ± 6.8%, but that's **optimistic**: those weights were tuned while looking at all 5 players, including the "held-out" one. That's **leakage**.
  - "learned on the other 4" mean **71.4% ± 7.5%**. That's the honest number for a guitarist the model has never seen.
- **What it taught us:**
  1. **Who's playing matters more than our tweaks.** ±7% across players is far bigger than the +0.5% gains we were chasing, so some of those small "wins" were probably noise.
  2. **The learned weights are unstable.** W_JUMP came out 0.975 in one fold and 3.9 in another. When the answer changes a lot depending on which 4 players you train on, the learner is fitting player quirks, not general rules.
  3. Report numbers like **71% ± 7%**, not "75%". The spread is part of the result.
- `eval.py` now also prints accuracy per player, so every change shows whether it helps most players or just the average.

### First neural net: BiLSTM for stage 2 (`python neural.py`)
- **Task:** for each note, predict which string (6 classes). The pitch then fixes the fret, so string accuracy = string+fret accuracy, the same score as `eval.py`.
- **Input per note:** pitch (as a learned 16-number **embedding**), interval from the previous note, time gap, chord size, and the fret it would land on for each string (-1 if impossible).
- **Model:** a **BiLSTM** reads the recording forwards and backwards, so each note's prediction uses what came before *and* after (like the DP looking at the whole song). A linear layer turns that into 6 string scores. **Masking** sets impossible strings to -infinity so they can never be picked.
- **Training:** cross-entropy loss, Adam optimizer, 12 epochs, 64-note windows in batches of 32. About 1 minute for all 5 folds on a laptop CPU.
- **Result (leave-one-player-out, same honest setup as the DP):**
  - NN: **76.9% ± 2.6%**
  - hand-built DP, learned weights: 71.4% ± 7.5%
  - per held-out player: 74.8 / 74.7 / 78.6 / 80.6 / 75.6
- **Why it's better:** it learns its own features (licks, scale shapes, how a phrase moves) instead of our 4 hand-written ones. It's also **much more consistent across players** (±2.6 vs ±7.5): it handled player 02 (DP's worst) far better.
- **Overfitting is visible:** train ~93% vs held-out ~77%. The model memorizes the 4 training players' habits beyond what transfers. That's the "only 5 people" problem. A big tab dataset is the fix.
- **Not yet guaranteed playable:** the NN picks each note's string independently at the end, so two simultaneous notes could land on one string. The hybrid (NN scores + DP constraints) fixes that.

## 2026-12-13: NN + DP hybrid, and the first real-audio reality check

**What:** the NN gives each note a probability per string ("G 70%, D 25%..."). The DP now adds a cost for each pick:
`W_NN × −log(probability)`. A 90% pick costs 0.1, a 10% pick costs 2.3, a 1% pick costs 4.6. So the DP follows the NN
unless that would mean a big jump or an impossible chord, and the output is always playable (one note per string, span ≤ 4).

**Why −log:** probabilities multiply along a path, costs add. Taking −log turns "most likely path" into "cheapest path",
which is exactly what the DP already finds. (Same trick as in speech recognition's Viterbi.)

**Result on GuitarSet labels (leave-one-player-out):** NN alone 76.9% ± 2.6% → hybrid **79.8% ± 2.7%** (W_NN=1).
W_NN 1, 3 and 10 were within 1% of each other: noise. W_NN was chosen on the same folds, so that's slightly optimistic.

**Saving a model:** `python neural.py save` trains on all 5 dev players and writes the 149k learned numbers to
`models/stringnet.pt` (600 KB). `tab.py --nn` loads it instead of retraining: train once, use many times.

**Reality check on our 2 real YouTube clips (Basic Pitch output):** the hybrid looked *worse*. Happy Birthday moved
from open position to frets 5–8; the Sweet Child riff (really at frets 12–15) got spread over frets 7–17 with big jumps.
Likely reasons: **domain shift** (GuitarSet's 5 players play jazz/funk/bossa comping mid-neck; a beginner song is
open position) and **noisy input** (Basic Pitch's extra/missing notes and odd timing feed the NN features it never saw
in clean labels). Two clips is a tiny sample, but they're the real use case. So the NN is opt-in (`--nn`) until it wins
on real audio. Lesson: a score on clean labels is not a score on the product.

## 2026-12-13: measuring the whole pipeline on real audio (`audio_eval.py`)

**What:** GuitarSet also has microphone recordings of the same 300 dev performances. We run Basic Pitch on them
(cached in data/guitarset/bp/) and compare with the real notes. A heard note "counts" if it has the right pitch and starts
within 50 ms of a real note (the standard tolerance in music transcription research).

**Two new words:**
- **precision** = of the notes Basic Pitch *heard*, how many were real (the rest are ghosts/overtones)
- **recall** = of the *real* notes, how many Basic Pitch heard (the rest were missed)
- **F1** = one number balancing both. Raising the loudness cutoff trades recall for precision.

**Stage 1 (Basic Pitch) at our cutoff (velocity ≥ 60):** precision 83.8%, recall 67.5%, F1 74.8%. The cutoff 60 was a
decent guess: F1 is flat from 45 to 60 and drops after. **A third of real notes are lost before stage 2 even starts.**

**Stage 2 on Basic Pitch's notes** (of the real notes it heard correctly, right string+fret? leave-one-player-out):
naive 43.7%, DP 67.2% ± 6.8%, **hybrid 74.9% ± 3.0%**. Compared with clean labels (DP 71.4%, hybrid 79.8%), noisy input
costs about 4–5%. The hybrid still wins clearly here, so its bad look on our YouTube clips is more about *style*
(GuitarSet's jazz/bossa vs a beginner song or rock riff) than about noise.

**End-to-end** (% of all real notes heard AND placed right): naive 29.2%, DP 45.6%, hybrid **50.6%**.

**The bottleneck is stage 1:** it drops ~32% of notes; stage 2 then gets ~25% of the rest wrong. And since "easy tabs
that sound right" is a fine goal, wrong/missing *notes* hurt more than a different-but-easy string.
Caveat: GuitarSet mics are clean studio recordings, so YouTube audio is probably worse.

## 2026-12-13: tuning Basic Pitch itself

**How Basic Pitch decides on notes:** its neural net outputs two grids (time × 88 piano keys, values 0–1):
"how sure am I a note is *sounding* here" and "how sure am I a note *starts* here". A second, non-learned step turns
those grids into notes using thresholds. We had been using the defaults.

**Trick to make tuning fast:** the neural-net part is the slow bit (≈0.3 s per recording) and doesn't depend on the
thresholds. So we save the raw grids once (data/guitarset/bp_raw/, 196 MB) and re-run only the cheap note-making step
(0.02 s) for each setting. 240 combinations in a few minutes instead of hours. (Caching the expensive step is a
general habit: separate what's slow from what you want to change.)

**Settings searched** (picked on players 00–03 by F1, checked on player 04):
onset threshold, frame threshold, shortest note, loudness cutoff.
Winner: onset 0.6 (was 0.5), frame 0.2 (was 0.3), **shortest note 70 ms (was 128 ms)**, velocity ≥ 45 (was 60).
Every top setting had the shorter minimum note: the default was throwing away fast notes in solos.
Player 04 (not used to choose): F1 70.7% → 75.7%.

Also: notes no string can play (e.g. above fret 20 on the high e) are now dropped right away.
`tab.py` and `audio_eval.py` share one function (`notes_from_raw`), so the test always measures what the app does.

**Result (all dev players):** recall 67.5% → **75.3%**, precision 83.8% → 80.3%, F1 74.8% → 77.7%.
End-to-end: DP 45.6% → **50.0%**, hybrid 50.6% → **56.1%**.

## 2026-12-13: ghost-note cleanup, a measured "no"

**Idea:** remove Basic Pitch's fake notes with rules. Overtones: a note exactly an octave (12), octave+fifth (19) or
two octaves (24) above a note starting at the same time. Repeats: the same pitch re-triggered within 0.3 s.

**First, sort the fakes by cause** (9,923 fake notes, dev players, tuned settings):
other/unexplained 45%, repeat of same pitch 19%, overtone 18.5%, right pitch but 50–150 ms off 14%, 1 semitone off 3%.

**Then check each rule against the REAL notes it would also delete:**
- overtone rule: removes 1,833 fakes but also 2,221 real notes (guitarists really play octaves: power chords, open chords)
- with a loudness condition ("overtone is < 0.7× as loud"): 1,148 fakes vs 760 real. F1 goes 77.7% → 77.7%. Nothing.
- repeat rule: always removes about as many real notes as fakes.

**Conclusion:** no rule added. From the outside, a ghost note and a real octave look the same (same timing, similar
loudness). Telling them apart needs a better *listener* (e.g. a transcription model trained on guitar), not rules on its
output. **Lesson:** always count what a filter wrongly removes, not just what it correctly removes. A rule that sounds
obviously right ("overtones are fake") can be a wash.

## 2026-12-13: the song-memory leak (`neural.py strict`)

All 6 GuitarSet players play **the same 30 songs**. So "leave one player out" still trains on the test songs, played
by the other 4 players. The NN could be memorizing songs, and a YouTube song is always new.
Strict test: hold out a player AND a third of the songs (3 groups by progression number), train on the rest.

| | new player | new player + new songs |
|---|---|---|
| NN alone | 76.9% | **70.9% ± 6.0%** |
| hybrid (NN + DP) | 79.8% | **76.5% ± 5.3%** |

(The strict version also trains on 1/3 less data, so part of the drop is that.) The hybrid holds up best because the DP's
physical rules don't depend on memory. The DP itself (71.4%) has 4 weights and can't memorize songs.
**Lesson:** leakage can hide in *what's shared* between train and test (songs), not just *who* is in them.
The data is the limit, so the next move is more data.

## 2026-12-14 (overnight): experiments while Nathan slept

### Guitar-TECHS: the first test on data nobody trained on
Guitar-TECHS (ICASSP 2025, CC BY 4.0) has 12 musical excerpts by a 3rd professional player on **electric guitar**,
recorded through an amp + mic, with MIDI per string (so string labels). New player, new songs, new instrument.
- Basic Pitch: F1 68.8% (GuitarSet: 77.7%). The literature review explains part of the gap: **Basic Pitch was
  trained on GuitarSet**, so its GuitarSet scores were flattered.
- String picking with perfect notes: DP 54.5%, hybrid 55.9% (GuitarSet: ~71-76%). This player plays higher on the neck
  (average fret 7.8 vs 5.3) and uses the G string a lot. Our pickers learned GuitarSet players' habits.
  Research sees the same: a model trained on GuitarSet drops to ~55 on other datasets. **More varied data is the fix.**

### High-fret penalty (fixes the Sweet Child regression)
New DP cost: `W_HIGH × (frets above 12)`. Tested on 3 sets at once so it can't overfit one:
W_HIGH=0.5: GuitarSet 75.0% → 75.7%, Guitar-TECHS 54.5% → 56.6%, **Sweet Child riff 0/16 → 16/16**.
Lesson: test a change on several different datasets; a real improvement helps all of them.

### Training the string NN on Basic Pitch's messy notes
Heard notes that match a real note get its string as the label; ghost notes stay in the sequence as context with no
label. Strict test (new player + new songs), end-to-end on Basic Pitch notes:
DP 49.7%, hybrid trained on clean labels 52.3%, **trained on clean + messy 53.6%** (better for 4 of 5 players).
Small but real: the NN learns to cope with the kind of input it'll actually get.

### Error analysis → removing the height cost
Of the DP's 13,090 wrong notes on GuitarSet dev: **90% are the right pitch one string over** (±5 frets), and
**79% are LOWER on the neck than the human played**. Solo lines are 45% wrong vs 17% for chord playing (chord shapes
constrain the choice; single-note lines don't). The height cost (0.04 per fret) was pushing every note down.
With the new high-fret penalty handling really high frets, the plain height cost can go: W_HEIGHT 0.04 → 0:
GuitarSet 75.7% → **77.2%**, Guitar-TECHS 56.6% → 56.4% (flat), Sweet Child still 16/16.
Lesson: look at *what kind* of mistakes a model makes before tuning; the pattern points at the cause.

### Note-level tab F1 (step 13)
Added the metric papers use: a note counts only if onset, pitch AND string/fret are right, and fake notes count
against it: `tab F1 = 2 × right / (heard + real)`. Our old "end-to-end" only punished missed notes.

### Real clips with the new costs (steps 15-16)
- Happy Birthday through the real app path stays in open position (average fret 1.0).
- **Fragility found:** the old Happy Birthday CSV at the new loudness cutoff has 2 quiet ghost notes, and those 2 notes
  flip the *whole song* to frets 7-12. The DP optimizes the whole path at once, so a few junk notes can drag
  everything. (Future fix: cost for notes Basic Pitch is unsure about, or let the DP skip low-confidence notes.)
- Speed: a **9-minute song (Sweet Child full video) takes 39 s** end to end on the Mac (Basic Pitch + DP), with
  other experiments running. The intro riff lands at frets 12-15 like the real tab.

### Fixes found by a unit test: isolated notes and ties (DP)
With the height cost at 0, a lone G3 went to fret 15 on the low E: the first note's own costs were never counted, and
exact ties had nothing preferring the easier spot. Fix: the first shape pays its own cost (span, high frets), and a
tiny tie-breaker W_HEIGHT=0.001 prefers lower frets. Costs 0.5 points on GuitarSet (its players often pick the higher
of two equally easy spots), but a beginner tab should never put a lone open-G note at fret 15.

### Two-pass DP (fixes the ghost-note fragility)
Plan the hand path on confident notes (velocity ≥ 60) only, then put quieter notes on the spot nearest the hand.
End-to-end GuitarSet 52.4% → 53.3%, Guitar-TECHS unchanged, and the Happy Birthday CSV is back in open position.
After tonight's cost fixes, **one-pass DP end-to-end: GuitarSet 50.0% → 52.4%, Guitar-TECHS 31.7% → 38.4%.**

### Timbre: hearing which string (step 12, your week-1 idea)
For each note, measure the "harmonic recipe" from the mic audio: loudness of overtones 2x..12x relative to the main
note, and how sharp each overtone drifts (stiffer, thicker strings drift more: *inharmonicity*). Small classifier:
recipe + pitch -> string. Acoustic-trained timbre on Guitar-TECHS **electric** single notes (2 unseen players):
41-50% right vs 35% for the lowest-fret rule. It partly transfers across instruments.
- **DP + timbre, strict GuitarSet test: 76.1% → 86.7%** (every player +7 to +15). Big, but...
- ...on a **different guitar** (Guitar-TECHS electric): only +2.4 (true notes 56.5 → 58.9; end-to-end 38.4 → 40.6).
  All GuitarSet players used the same guitar and mic, so timbre partly learned *that guitar*.
- Per-recording normalization (subtract each recording's average recipe) HURT on both sets. Not used.
- On our 2 YouTube clips it made the tabs worse (Sweet Child riff scattered over frets 7-15).
- Decision: `tab.py --timbre` is opt-in, like `--nn`. To make timbre work for real it needs training audio from
  many guitars and mics: GOAT (amp-augmented), EGDB, Guitar-TECHS players 1-2.
  Lesson: a +10 that comes from one guitar is really "+10 on that guitar". Always test on a different source.

### Re-learning the DP weights with the new high-fret cost
Coordinate descent (`tune.py learn`) halved W_JUMP and W_STRING: GuitarSet +0.3, Guitar-TECHS +0.4, but the Sweet
Child riff dropped 16/16 → 11/16. Gains that small are noise; a clear regression on a real riff isn't. Kept the
current weights. The DP's hand-built weights are near their limit: the remaining gains are in data and timbre.

### Timbre trained on more guitars (the fix for "it learned one guitar")
Added Guitar-TECHS players 1-2 (single notes + scales, mic and direct input: 14,742 notes, other guitars/amps) to
the timbre training. Test: Guitar-TECHS player 3's music (unseen player and songs):
| P3 music, mic | no timbre | GuitarSet-only timbre | GuitarSet + TECHS P1-P2 |
|---|---|---|---|
| true notes | 56.5% | 58.9% | **67.6%** |
| end-to-end (Basic Pitch) | 38.4% | 40.6% | **46.4%** |
**More guitars in training = timbre transfers.** (Caveat: Guitar-TECHS players may share some recording gear.)
Still scrambles our 2 YouTube clips, and the Sweet Child clip is a full band with distortion: other instruments'
overtones pollute each note's recipe. Timbre stays opt-in; isolating the guitar first (Demucs) is the likely next step.

### Demucs (separate the guitar from a band)
Installed in its own venv (`third_party/demucs-venv`), model htdemucs_6s has a "guitar" stem. ~2 s per second of
audio on the Mac (with other jobs running). Added `tab.py --separate`. **Not measured**: we have no labeled band
recordings, and I won't call it a win from one clip. A proper test needs mixed songs with known guitar notes
(e.g. mix GuitarSet/Guitar-TECHS guitar with other stems, or a dataset with stems).

### YourMT3+ vs Basic Pitch (the "better listener" test) — big win
Test: GuitarSet progression 3, which YourMT3+'s checkpoint never trained on (it saw progressions 1-2).
Basic Pitch trained on all of GuitarSet, so this test is *tilted toward Basic Pitch* and YourMT3+ still wins:
| listener | precision | recall | F1 | end-to-end (DP) |
|---|---|---|---|---|
| Basic Pitch (tuned) | 79.8% | 75.2% | 77.4% | 51.6% |
| **YourMT3+** | **86.5%** | **86.5%** | **86.5%** | **65.7%** |
Why it's better: it's a big Transformer (audio → note "words", like translating a sentence) trained on many
datasets and instruments; Basic Pitch is a tiny CNN built to run in a browser. Trade-off: ~1-4 s of compute per
second of audio on the Mac CPU vs Basic Pitch's ~0.1 s. For an app that's fine (process once, then cache).

### Demucs, measured (fake band mixes with known notes)
10 GuitarSet recordings + real-song accompaniment (Sweet Child minus its guitar), equally loud. Basic Pitch F1:
clean guitar 79.0% | guitar + band 65.9% | **Demucs(guitar + band) 76.5%**. Separation recovers most of the loss.
How the test works: we can't label a real band recording, so we *make* one where we already know the guitar notes.

### Best pipeline so far: YourMT3+ → DP × timbre = 74.7% end-to-end
`tools/best_pipeline.py`, GuitarSet progression 3 (no model trained on it), each player held out:
| listener | string picker | end-to-end | tab F1 |
|---|---|---|---|
| Basic Pitch | DP | 52.1% | 53.5% |
| Basic Pitch | DP × timbre | 61.5% | 63.1% |
| YourMT3+ | DP | 65.5% | 65.5% |
| **YourMT3+** | **DP × timbre** | **74.7%** | **74.7%** |
The two upgrades stack: a better listener (+13) and hearing the string (+9). Neither was "tweak the DP";
both were "use a better model / better evidence". Caveat again: GuitarSet = one guitar, so timbre's share is
flattered; on a new guitar expect less (see Guitar-TECHS).
- Timbre weight sweep (0.5 / 1 / 2 / 4): W=1 is best or tied on GuitarSet (74.7%) and Guitar-TECHS (67.6-67.8%). Kept 1.

### YourMT3+ on electric guitar: worse than Basic Pitch (the domain-shift lesson again)
Guitar-TECHS P3 (electric through an amp, mic'd): Basic Pitch F1 68.8% vs **YourMT3+ 54.2%** (recall only 43.6%).
Diagnosis of the 945 missed notes: 546 never heard at all, 218 heard 50-200 ms off, 149 heard as another pitch,
32 octave errors. Even counting notes it labeled as piano/bass only raises recall to 51%.
Tried merging (YourMT3+ notes + Basic Pitch notes it didn't hear): never beats the better single listener
(GuitarSet 82.5-85.9 vs 86.5; Guitar-TECHS 59.6-61.9 vs 68.8). Extra notes bring as many fakes as real ones.
**Rule for now: acoustic → `--listener ymt3`; amped electric → Basic Pitch (default).**
Lesson: "best model on the benchmark" ≠ best on your audio. Test every model on audio like your real use case.

### The string NN vs the new DP (strict, 5 players)
| | DP alone | NN alone | hybrid W_NN=0.3 | hybrid W_NN=1 |
|---|---|---|---|---|
| NN hidden 128, dropout 0.4, capo copies | 76.1% ± 6.1 | 76.2% ± 2.9 | **79.5% ± 4.1** | 78.9% ± 3.8 |
The NN still helps on average (+3.4), but unevenly: players 03/04 gain ~10, players 00/01 lose 1-3. A bigger NN
with more dropout plus a *lighter* weight (0.3) works best now that the DP is stronger: the NN should nudge, not
steer. Earlier draft of this entry said the NN "stopped earning its place": that was from 3 of 5 folds. Lesson:
don't conclude before all folds are in.

### Timbre v2: decay features (the "real fix" for open strings)
Added, per note: how each harmonic's loudness changes from 20 ms to 120 ms after the pluck, plus the overall
loudness drop (38 features, was 25). Open strings ring longer, fretted ones get damped by the finger.
- GuitarSet strict: open-string notes 86.8 → 91.4%, fretted 86.8 → 86.9%, overall DP × timbre 86.8 → 87.2%.
- Guitar-TECHS P3 (different guitar): GuitarSet-only timbre 58.9 → 62.6%; with Guitar-TECHS training ~same (67.8%).
- Happy Birthday YouTube clip with `--timbre`: now identical to the clean open-B tab (v1 moved it to G fret 4/5).
- Sweet Child (distorted Les Paul in a band): still scrambled, even after Demucs. Timbre has never heard
  distortion → EGDB's amp-rendered versions are the next training data.
Bug caught on the way: notes at the very end of a file gave an empty audio slice → NaN features → training would
silently break. Now asserted (`np.isfinite`).

### Timbre + EGDB (electric guitar, clean + Marshall amp)
`tools/egdb_timbre.py`, true notes, DP vs DP × timbre:
| test | no timbre | timbre: GuitarSet + TECHS | timbre: + EGDB |
|---|---|---|---|
| EGDB clips 216-240 via JCjazz amp (new clips, new amp) | 51.5% | 42.6% | 52.4% |
| Guitar-TECHS P3 music (new guitar) | 56.5% | 67.8% | **70.2%** |
Pattern all night: timbre trained on one kind of guitar hurts on another; each new guitar/tone added helps.
The saved model now trains on GuitarSet + Guitar-TECHS P1-P2 + EGDB (except its test clips).
Honest caveat: on our 2 unlabeled YouTube clips timbre's choices flip between versions (Happy Birthday open B ↔
G fret 4). Without labels for those, we can't say which is right. `--timbre` stays opt-in until we have a labeled
test that looks like YouTube covers (e.g. Nathan recording himself playing known tabs; that's also the video plan).
- Listener rematch on EGDB test clips (electric, JCjazz amp): Basic Pitch F1 74.3%, YourMT3+ 75.3% (end-to-end
  DP 36.4 vs 39.5%). So YourMT3+ ≥ Basic Pitch on 2 of 3 test sets; its collapse is Guitar-TECHS-specific.
  Updated rule: YourMT3+ for acoustic (+9 F1); for electric it's a coin flip, test on your own audio.
- More EGDB amp tones in timbre training (`tools/egdb_timbre.py mesa`), true notes, DP × timbre:
  | training adds | JCjazz (unseen amp) | Plexi (unseen crunchy amp) | Guitar-TECHS P3 |
  |---|---|---|---|
  | nothing (no timbre at all) | 51.5% | 51.5% | 56.5% |
  | DI + Marshall | 52.4% | 49.7% | 70.2% |
  | **DI + Marshall + Mesa (high gain)** | **54.6%** | **54.4%** | **70.5%** |
  | all 4 tones (+ Ftwin, clean-ish) | 53.0% | 52.4% | 70.2% |
  The distorted tone (Mesa) helped most on the other distorted tone (Plexi). The 4th clean-ish tone added nothing:
  variety matters, not just volume. Saved model uses DI + Marshall + Mesa.
- But on the Happy Birthday YouTube clip, the Mesa-trained timbre now moves it to frets 5-8 (worse; the plain DP
  gives the easy open-position tab). Every timbre version so far scores better on the labeled sets and does
  something different on the unlabeled YouTube clips. **The missing piece is a labeled test that sounds like a
  YouTube cover** (phone/camera mic, room sound, acoustic). Nathan recording ~10 short clips of known tabs would fix
  that, and it's the same test set the video plan needs.
- Best pipeline rerun with timbre v2 (decay): YourMT3+ → DP × timbre 73.7% ± 4.5 (v1: 74.7%). Within noise;
  v2 kept because it transfers better to new guitars. README/report now quote the current-code number.
- Final scoreboard (`final_eval.py`, timbre v2, bigger NN): DP × timbre 87.2% true notes / 64.0% end-to-end
  (Basic Pitch) is the best string picker. Light hybrid × timbre 85.3 / 62.1, hybrid × timbre 81.7 / 58.4.
  The NN and timbre answer the same question (which string?); timbre answers it from evidence, the NN from
  habits of 5 players, so stacking the NN on top only adds noise. NN stays opt-in until DadaGP-sized data.

### YouTube-proxy test: degrade GuitarSet like a phone + YouTube would (`tools/degrade_test.py`)
ffmpeg: cut lows < 150 Hz and highs > 7 kHz (phone mic), short room echo, compressor, 64 kbps AAC. Labels stay
exact because it's the same performance. Progression 3, each player held out, true notes:
| | DP | timbre trained clean | timbre trained clean + degraded copies |
|---|---|---|---|
| degraded audio | 75.9% ± 6.4 | 84.4% ± 3.5 | **86.9% ± 1.7** |
Good news: timbre survives bad audio (84% vs 87% on clean). Training on degraded copies ("augmentation", same
idea as the capo copies for the NN) closes the gap. But adding those copies to the full model cost 2-5 points on
EGDB's electric tests (JCjazz 54.6 → 52.7, Plexi 54.4 → 49.8; Guitar-TECHS unchanged). Not in the saved model yet;
`timbre.degraded_features()` is ready for when real phone recordings can decide. Trade-offs like this are why a
test set that matches the real use case matters more than any single score.

### Listeners + full pipeline on YouTube-like audio (`tools/degrade_listeners.py`, player 00, progression 3)
| | clean F1 | degraded F1 |
|---|---|---|
| Basic Pitch | 74.3% | 72.8% |
| YourMT3+ | 86.2% | **82.5%** |
YourMT3+ keeps a ~10-point lead on phone-quality audio. Full pipeline on the degraded audio, end-to-end:
YourMT3+ → DP 71.4%, → DP × timbre 74.4% (trained clean), 74.9% (trained clean + degraded).
One player (the easiest one, DP 85.5% on clean), so treat it as a sanity check, not a final number.
For acoustic YouTube covers the evidence now points at: `--listener ymt3 --timbre`.

### Two different goals: "easy to play" vs "where the original player played"
Every score in this project measures goal 2: did we put each note where the *recording's* guitarist did?
Your product idea from earlier was goal 1: a tab that sounds right and is easy to play. The two disagree: on
Happy Birthday, the default (DP alone) gives open-position chords near the nut; `--best` (YourMT3+ + timbre)
moves to frets 5-7 because it *hears* that the notes sound like they're on thicker strings higher up.
Both are legit; they're different features. So `tab.py` now has: default = easiest playable positions;
`--best` = try to copy the original player. A future web app could show both ("easy version" / "as played").
- Decay window gap sweep: 60 ms 87.5% / 100 ms 87.2% / 150 ms 87.3% (open strings 89.2 / 91.4 / 90.9). Noise-level;
  kept 100 ms. When every setting scores the same, the feature matters, the exact knob doesn't.
- Demucs on audio that's already solo guitar (10 GuitarSet recordings, Basic Pitch F1): clean 79.0 → 79.4,
  YouTube-like degraded 78.2 → 77.9. Neutral on solo guitar, +10.6 on band mixes → `--separate` is safe to use
  whenever there might be other instruments. Cost: ~1-2 s per second of audio. Could become the default.
- Sweet Child band clip, `--separate --best` (YourMT3+ + timbre on the Demucs guitar): YourMT3+ turns the riff's
  ringing notes into repeated re-plucks (B15 B15 B15...) → messy tab. Default Basic Pitch (with or without
  `--separate`) gives the right riff. Same lesson as the electric datasets: for distorted electric, use the default.

### Where the best picker still fails on a new guitar (Guitar-TECHS P3, DP × saved timbre, true notes: 70.9%)
- 25.7% of notes one string off, 2.5% two strings, <1% more.
- Direction: 22.2% we played *lower* on the neck than the player, only 6.9% higher.
- 5.6%: we picked an open string the player didn't use.
So the remaining error is mostly "this player sits higher up the neck than our hand model likes". That's style,
not physics → good next ideas: a per-song "position" estimate (the video plan does exactly this: the hand's
position on the neck tells the DP where to be), or a user knob ("easy / as played / high position").

### Upper bound for the video idea (`tools/video_oracle.py`)
"Oracle" experiment: pretend a camera tells the DP roughly where the fretting hand is (the real player's average
fretted position over a 2-second window, so smooth and coarse like hand tracking would be). Extra DP cost:
W_VIDEO × |lowest fret of the shape − hint| (open strings free). True notes, no timbre/NN:
| | no video | W=0.2 | W=0.5 | W=1 |
|---|---|---|---|---|
| GuitarSet dev | 76.7% | 87.5% | 90.4% | **91.7%** |
| Guitar-TECHS P3 (new guitar) | 56.5% | 63.6% | 70.5% | **72.9%** |
This is the *ceiling*: a perfect camera. Real MediaPipe tracking will be noisier, so the real gain is smaller.
But it says the video plan is aimed at the right problem: the remaining errors are mostly "wrong area of the
neck", and that's what a camera sees and audio can't. An oracle test like this is a cheap way to decide
whether a big feature is worth building *before* building it.
- Same oracle with tracking error (one random offset per 2-s chunk, like a camera drifting):
  | error | GuitarSet best | Guitar-TECHS best |
  |---|---|---|
  | none | 91.7% (W=1) | 72.9% (W=1) |
  | ±2 frets | 86.2% (W=0.5) | 68.2% (W=1) |
  | ±4 frets | 81.0% (W=0.2) | 62.1% (W=0.5) |
  (noisy rows = mean of 5 random draws of tracking error; first version used 1 draw and was ~1-2 points high)
  (no video: 76.7% / 56.5%). **Design target for Phase 2.75: hand position within ~2 frets.** And the noisier
  the tracking, the less the DP should trust it (lower W): at ±4, W=1 makes GuitarSet *worse* (73.0%).
  Same lesson as timbre and the NN: an extra opinion helps only if its weight matches how reliable it is.
- Do video and timbre stack? Guitar-TECHS P3, true notes, mean of 5 random tracking-error draws:
  DP 56.5% | DP × timbre 70.9% | DP + video(±2) 68.2% | **DP × timbre + video(±2) 76.1%**. Yes, they add up
  (they catch partly different mistakes).
  Caveat found along the way: with a single random draw, "DP + video(±2)" came out 70.2% in one script and 65.6%
  in another. One draw can swing ±2-5 points, so all noisy numbers above are now averaged over 5 draws.
- How often must the camera update? Perfect hint averaged over a window (W=0.5):
  1 s 91.1% / 72.0% | 2 s 90.4% / 70.5% | 4 s 89.7% / 66.3% | 8 s 87.9% / 64.6% (GuitarSet / Guitar-TECHS).
  Even a very smooth, slow position estimate (8 s!) helps a lot; finer is better on the solo-heavy electric set.
  So the camera doesn't need to catch every note, just "which part of the neck, roughly, right now": that's
  exactly your week-1 plan (relative hand motion, calibrated by audio anchor notes).

## 2026-12-14: Reading text tabs + scoring by order (alignment)
- **Why:** to test on my own phone clips I need the real tab in a form the code can read. Typing Python lists
  (like the Sweet Child riff in viz.py) doesn't scale.
- **`tabparse.py`:** text tab -> columns of (string, fret). Each of the 6 lines is a string (top = high e), each
  number is a fret, numbers in the same column are a chord, left-to-right is the order. Hammer-ons (`0h2`) and
  slides (`5/7`) are two notes; a bend (`12b14`) is one note; `x`, `~`, `( )`, bar lines, chord names and lyrics
  are ignored.
  Self-test: all 300 dev GuitarSet tabs drawn by `render()` and read back come out identical.
- **Text tabs have no timing**, so `score_clip.py` matches notes by ORDER: it lines up our pitch sequence with the
  tab's so the most pitches agree (longest common subsequence: the same DP idea as our fret picker, on two
  sequences). Then: heard = tab notes found, placement = of those, same string+fret, end-to-end = both.
- **Checked against the real thing:** on 30 GuitarSet recordings, order matching scores ~2-3 points higher
  than the strict 50 ms timing match (55.9 vs 53.8% end-to-end), because it can pair notes that are a bit off in
  time. Fine for comparing settings, not for comparing to published numbers.
- **Gotcha:** the tab must cover exactly what the clip plays. Sweet Child clip plays the riff ~6x, tab has it 2x:
  100% end-to-end, 82 "extra" notes ignored.

## 2026-12-14: Capo
- A capo at fret N = a guitar tuned N semitones higher. Tabs for capo songs write frets relative to the capo
  (Kenneth's "Capo: Fret 3" tabs: his "2" sounds like fret 5).
- So `make_tab(capo=N)` shifts every heard note down N semitones, then runs the normal picker: frets come out
  capo-relative, exactly like the tab. Notes lower than the capo allows get no spot.
- `tab.py --capo N`; `score_clip.py` reads "Capo: N" from the tab file by itself (or `--capo N`).

## 2026-12-14: Video phase step 1: finding the hand (MediaPipe)
- **MediaPipe Hand Landmarker** (Google, free): a small neural net that finds up to 2 hands in an image and
  returns 21 points per hand (wrist, knuckles, fingertips) as x,y from 0 to 1. Runs in its own venv
  (`third_party/video-venv`) because it pins its own package versions. `tools/hand_track.py` runs it at 10
  frames/second and writes fingertip positions over time to `video/tracks/<clip>.csv`.
- **Test clips:** 6 free stock clips from Pexels (no audio, no fret labels). 3 show the whole neck.
- **Results:**
  - Fretting hand fully in frame: found in 98% and 88% of frames.
  - Hand cut off by the frame edge and seen from behind the neck: 26%.
  - **Lesson:** the whole fretting hand must be in the shot.
- **Blocker for turning hand -> fret:** every stock clip has a moving camera (pans, zooms). The plan (mark the
  nut + 12th fret once, fret spacing does the rest) needs a static camera. Options: film static (my calibration
  video, Kenneth's videos), or detect the neck/frets in every frame (fret wires are bright thin lines).
- **Fret spacing rule:** fret n sits at L * (1 - 2^(-n/12)) from the nut (L = scale length); the 12th fret is
  exactly halfway. Each fret is ~5.6% shorter than the one before.

## 2026-12-14: First real YouTube test (Kenneth Acoustic, Blinding Lights easy version, intro m6-9)
- Tab read from the video's on-screen tab (frames), kept private in `tabs/private/`. 46 notes, capo 3.
- Default: heard 100%, placement 95.7%. `--best`: heard 100%, placement 100%.
- **Too easy to tell the pickers apart:** "lowest fret" (the naive picker) also gets 100% on these notes. Easy
  versions live in open position, so the obvious spot is the right one. Need songs played higher on the neck.
- **Real problem it showed: extra notes.** ~30% of our notes aren't in the tab (19 of 65 default, 17 of 63
  `--best`): overtones (a 5 next to a 0), doubled notes, maybe the muted x hits. Order matching ignores them,
  but in a tab you'd read they're junk. Need a precision number, not just heard/placement.

## 2026-12-14: First real YouTube test set (4 Kenneth Acoustic songs, 151 notes)
- Sections read from his on-screen tabs (frames of the video), kept private in `tabs/private/`:
  Blinding Lights easy (46 notes, capo 3), 24K Magic (36, capo 1, up to fret 10), Bad Romance (44), No.1 Party
  Anthem (25). Times from the yellow cursor + tempo.
- `score_clip.py` now also prints **precision** = % of our notes that are real tab notes (the rest is junk).
- End-to-end (precision):

  | song | default (Basic Pitch -> DP) | `--best` (YourMT3+ -> DP x timbre) |
  |---|---|---|
  | Blinding Lights | 95.7% (71%) | 100% (73%) |
  | 24K Magic | 41.7% (74%) | 86.1% (88%) |
  | Bad Romance | 88.6% (71%) | 84.1% (86%) |
  | No.1 Party Anthem | 76.0% (80%) | 80.0% (83%) |
  | **all 151 notes** | **77.5% (73%)** | **88.7% (81%)** |

- 24K Magic (the only song up the neck) is where it matters: default placed only 43% right, `--best` 89%.
  Split: YourMT3+ alone 77.8%, + timbre 86.1%. Basic Pitch + timbre only 50%.
- **Bug found by real audio:** YourMT3+ sometimes reports the same note twice at once (9 of 52 notes on Bad
  Romance, 9 of 19,954 on GuitarSet!). One pitch twice at once = 2 strings = hand dragged 5 frets up: every
  wrong note was "same pitch, one string lower, 5 frets higher". Fix `tab.drop_unison_repeats` (keep the 1st
  copy within 50 ms): Bad Romance `--best` 54.5% -> 84.1%; GuitarSet best pipeline 73.7 -> 73.8% (no harm).
- Lesson: GuitarSet never showed this bug. Real YouTube audio finds problems lab data can't.
- Caveats: one player, one guitar, short sections, and the answer key is my reading of his tab.
- Song 5, Here Comes the Sun (33 notes, capo 2, frets 5-10): default 75.8%, Basic Pitch + timbre 93.9%,
  YourMT3+ alone 33.3%, `--best` 78.8%. YourMT3+ missed 18% of the notes here (heard 81.8% vs 100%) but its
  notes are cleaner (precision 90% vs 66%). Timbre is the hero on this one (+18 points with Basic Pitch).
  Running total, 5 songs / 184 notes: default 77.2%, `--best` 87.0%.

## 2026-12-14: First REAL video test (MediaPipe on Kenneth's videos)
- Kenneth's camera never moves, so the neck is mapped once per video: x of the nut and of the 12th fret wire,
  then the fret rule (fret n at L*(1-2^(-n/12)) from the nut) gives every fret. Fits to ~1/3 fret.
- Hand position = the fret under the fretting hand's index fingertip. `tools/kenneth_video.py` compares it with
  his tab (each fretted tab note timed by aligning it with the notes we heard) and feeds it to the DP as
  W_VIDEO * |lowest fretted fret - hint|, hint = average over 2 s (same as the oracle).
- Bugs/fixes on the way:
  1. When MediaPipe missed the fretting hand, the picking hand (over the soundhole) was used: errors of 20 frets.
     Fix: ignore any hand past fret 17.
  2. Fretting hand found in only ~half the frames (small in a wide shot). Fix: run MediaPipe on a zoomed crop of
     the neck area (`hand_track.py ... 0.35,0.1,0.95,0.65`): found in ~100% of frames.
- **Camera vs tab** (49 fretted notes, 2 songs that go up the neck): within 2 frets 74% / 87%, typical miss
  1.2-1.5 frets, reads ~1 fret low (the index finger sits on the lowest fret of the hand shape).
- **End-to-end on Here Comes the Sun + 24K Magic (69 notes):**

  | | no video | + video (W 0.5) |
  |---|---|---|
  | Basic Pitch -> DP | 65.2% | **88.4%** |
  | Basic Pitch -> DP x timbre | 91.3% | 91.3% (92.8% at W 0.2) |
  | `--best` (YourMT3+ -> DP x timbre) | 82.6% | 82.6% |

- Read: video alone fixes about as much as timbre, and they fix the SAME mistakes (together barely more).
  `--best` doesn't gain because its misses are notes YourMT3+ never heard (video can't add notes).
- Caveats: 2 songs, 69 notes, W picked on the same data, one guitarist. Only says "it works", not how much.

## 2026-12-14: Video test on all 9 Kenneth songs (286 notes)
- Added Risk It All, Feel Good Inc. (capo 1), luther (frets 6-12), With or Without You. Neck maps for all 9
  read off the fret-dot inlays (every inlay within ~0.1 fret of the fret rule). Hand found in 94-97% of frames.
- **My own reading mistake, caught by the score:** With or Without You scored 0% heard because I read the tab
  one string line off (B/G/D, not e/B/G). A wrong line = wrong pitch, so "heard" collapses; every other song was
  80-100% heard, which checks those readings.
- **Camera vs tab:** within 2 frets on 162 of 173 fretted notes (94%); reads ~1 fret low on average.
- **End-to-end, all 9 sections (286 notes), plain DP (no two-pass):**

  | | no video | + video W 0.5 | + video W 1 |
  |---|---|---|---|
  | Basic Pitch | 69.2% | 86.0% | 86.4% |
  | Basic Pitch + timbre | 74.8% | 85.3% | 87.4% |
  | `--best` (YourMT3+ + timbre) | 78.7% | 86.0% | 85.7% |

- With video, all three end up ~86%: video makes the fast pipeline (Basic Pitch) as good as `--best`.
  Biggest rescues: Feel Good Inc. 42 -> 96%, Risk It All 24 -> 73%, 24K Magic 42 -> 81% (Basic Pitch).
  Video also undoes timbre's mistakes (With or Without You: timbre 24% -> 84% with video).
  One song got a bit worse with video: luther (67 -> 61%, Basic Pitch).
- **Side finding to check:** the two-pass DP in tab.py/score_clip (quiet notes can't steer the hand) scored much
  lower than plain DP on 2 songs (Here Comes the Sun 75.8 vs 90.9%, With or Without You 28 vs 84%). It was tuned
  on GuitarSet; may not hold on real covers.
- Caveats: one player, short sections, W picked on the same notes, neck mapped by hand.

## 2026-12-14: Two-pass check (`tools/two_pass_check.py`)
- Question: does "quiet notes can't steer the hand" still help? Swept the loudness cutoff (45 = plain DP).

  | test | 45 (plain) | 50 | 55 | 60 (old) |
  |---|---|---|---|---|
  | GuitarSet all dev, DP | 52.4% | 52.9% | 53.4% | 53.3% |
  | GuitarSet prog 3, DP x timbre | 59.4% | 60.2% | 60.4% | 60.0% |
  | Kenneth 9 songs, DP | 69.2% | 69.2% | 69.9% | 69.6% |
  | Kenneth 9 songs, DP x timbre | 74.8% | 79.7% | 82.9% | 78.7% |

- My guess (two-pass hurts on real covers) was wrong overall: 2 songs got worse, others better. Plain is never best.
- Cutoff 55 is best or tied on every row -> `STRONG_VELOCITY = 55`. Biggest effect with timbre on real covers.
- Lesson: a 2-song pattern isn't a conclusion; run the sweep.

## 2026-12-14: Local web app (`web/`)
- Goal (me): a demo for a project video + GitHub, not a public site. Runs on my Mac: `.venv/bin/python web/server.py`,
  open http://127.0.0.1:8000. 127.0.0.1 means only this computer can reach it.
- **Server** (`web/server.py`, FastAPI): a small Python program that waits for requests from the page.
  `/api/transcribe` takes a file or link and runs the same `tab.make_tab` as the command line; `/api/score` runs the
  same alignment as `score_clip.py`, so the page and the scripts give the same numbers (Bad Romance: 88.6% both).
  Uploads get converted to wav with ffmpeg first (phone .m4a/.mov work).
- **Page** (`web/static/`, plain HTML/CSS/JS, no framework): layout ideas from Klangio (one drop box, then options)
  and Songsterr (play along with a moving cursor, slow down, loop).
- **Why not alphaTab yet:** it needs rhythm (quarter/eighth notes) and we only know note start times. So the tab is
  drawn by time: each note sits where it happens. Real notation = a later "rhythm" project.
- **"Our tab" playback:** Karplus-Strong synthesis. Fill a short loop with random noise, then keep averaging
  neighbors; the noise smooths into a pitch that fades like a plucked string. Loop length = 1/frequency.
  Lets me hear if the tab sounds right without a guitar.
- Bug I hit: uploading a .wav made ffmpeg read and write the same filename. Fix: save the upload as `<id>_upload.wav`.

## 2026-12-14: Record button (web app)
- Record straight from the Mac mic in the page (MediaRecorder -> .webm/Opus -> server -> ffmpeg -> wav -> same pipeline).
- Browsers "clean" mic audio for calls: noise suppression, echo cancelling, auto gain. Those treat a sustained guitar
  note like noise and pump the volume, so all three are switched off (getUserMedia constraints).
- Level meter = loudest sample each frame; aim for the bar to reach the yellow, not the red (red = clipping).
- Test: a .webm (Opus) copy of the Bad Romance clip gives the same 55 notes as the .wav, so compression is fine.
  Couldn't test the mic itself automatically (headless Chrome can't open a mic on this Mac).

## 2026-12-15: Rhythm step 1, finding the beat (`tools/beat_eval.py`)
- Problem: our tab is laid out in seconds; real tabs are in beats and measures. Plan: (1) find the beats,
  (2) snap notes to a beat grid (quantize, a DP again), (3) render real notation with alphaTab.
- **Beat tracking** = mark every beat (the foot-tap) and every downbeat (beat 1 of a measure).
  Beat This! (CPJKU 2024, open model) vs librosa (classic: find note onsets, guess a steady tempo, fit a grid).
  Beat This! is in its own venv because its torchaudio didn't match our torch version.
- **Score:** F-measure with a 70 ms window (standard). GuitarSet dev, 300 recordings (players played to a click,
  so the labels are exact):

  | | beat F | downbeat F | tempo ±4% |
  |---|---|---|---|
  | Beat This!, comp | 95.5% | 93.2% | 88.7% |
  | Beat This!, solo | 66.2% | 44.7% | 66.0% |
  | librosa, all | 49.7% | - | 60.7% |

- Solos are much harder: a melody doesn't hit every beat, so there's less pulse to hear. Strumming = easy.
- In the app: dotted line per beat, bold numbered bar line per downbeat, BPM in the header.
  Bad Romance clip: ~115 BPM, 4 bars, which matches the tab's pickup + measures 2-5.

## 2026-12-15: Rhythm step 2, quantization (`rhythm.py`, `tools/rhythm_eval.py`)
- **Quantize** = snap each note's time onto a beat slot. Each beat gets split into k slots: 1 quarter, 2 eighths,
  3 triplets, 4 sixteenths. Which k? A DP over beats (same Viterbi idea as the string picker):
  cost = timing error² (how far notes move) + complexity (finer splits cost more, so sloppy 8ths don't become
  16ths) + switching (songs stay straight or swung) + a big cost for squeezing 2 notes into 1 slot.
- **Problem: no answer key.** GuitarSet has exact times and beats but no written rhythm. So:
  - Measured human sloppiness on GuitarSet: median 23 ms off the nearest 16th slot (90% within 52 ms).
  - Synthetic songs with a known answer + that much noise (+15 ms beat-tracker noise), 25% swung,
    5% fills in the other feel. Tuned on one set of songs, scored on another:
    nearest 8th 67.8%, nearest 16th 83.6%, 1/12 grid 60.2%, **DP 95.6%**.
    (A finer grid is worse: it "explains" every wobble with a weird rhythm.)
  - Sanity check on real GuitarSet (true beats): triplet beats Jazz 77%, Funk 5%, Rock 16%. It hears swing.
  - Beat This! beats vs true beats -> same snapped time for 85.8% of notes (real cost of beat-tracking errors).
- Caveat: the switch weight went to the top of the search grid; fake songs never change feel much, real ones might.
- Bug fixed: a note just before a beat snapped forward onto the same slot as the note on the beat. Now notes up to
  1/8 beat early belong to that beat, so the DP sees the clash. Two detections ~50 ms apart (rolled strum / junk)
  still can't both fit; the later one goes a 16th later.
- App: "Snap to beat" (default on) draws and plays notes at their slot, so "Our tab" plays the guessed rhythm.

## 2026-12-15: Rhythm step 3, real tab with alphaTab (`notation.py`, web Sheet view)
- **alphaTex** = alphaTab's text format: `3.2.8` = fret 3 on string 2, an eighth note; `(0.1 2.3).4` = a chord,
  a quarter; `r.4` = rest; `{d}` dotted; `{tu 3}` triplet; `|` bar line. alphaTex counts strings from high e = 1.
- `notation.py` writes it beat by beat: inside a beat, each note lasts until the next note (or the beat's end).
  Shortcut: notes never ring across a beat line, so sustained notes show as shorter notes + rests.
- Bars come from Beat This!'s downbeats; a pickup before the first downbeat becomes its own short bar
  (Bad Romance: a 3/4 pickup, then 4/4 bars, matching the real tab).
- alphaTab 1.9.0 is copied into `web/static/vendor/alphatab` (MPL-2.0; Bravura font OFL; Sonivox soundfont),
  so the demo works offline. Tab-only mode hides rhythm stems by default: turned on (`rhythmMode`).
- **Guitar Pro export**: alphaTab's Gp7Exporter writes a .gp file (a zip inside). Test: 5 bars, all 55 notes.
- App: Sheet (default) / Timeline views; "Show standard notation" adds the music staff above the tab.

## 2026-12-24: Hand-position hint from the player (my idea)
- Idea (me): my video cut off the top of the neck, so let me just type where my hand started.
  It's a manual version of the video hint: one number instead of a camera.
- How: one more DP cost, like timbre/video: a fretted shape costs W_HINT x |lowest fret - hint|.
  Open strings are free (they're playable from anywhere). Two flavors: "start" (first 3 s, then the picker is
  free to move) and "whole clip".
- Test (`tools/hint_eval.py`), Kenneth's 9 sections, hint = fret of the first fretted note in the tab:

  | | no hint | start (W 1) | whole (W 0.5) |
  |---|---|---|---|
  | Fast | 69.9% | 82.9% | 84.6% |
  | Best | 78.7% | 84.6% | 80.8% |

- One typed number ~ as good as the camera (~86%). "Start" is the safer default: on 24K Magic the hand moves up
  mid-clip and "whole" fought it (Best 86% -> 61%).
- Caveats: weights picked on the same 9 songs; the hint was exactly right (a real player might be a fret off).
- App: "Hand starts at fret" box (blank = auto) + "stays there" checkbox. Feel Good Inc. via the app: 35% -> 96%.

## 2026-12-24: iPhone upload bug + steady-tempo playback
- **Bug:** my iPhone video wouldn't upload ("couldn't read that file as audio"). iPhones store TWO audio tracks:
  normal stereo (AAC) and spatial audio (Apple APAC, 4 channels). ffmpeg picks the track with the most channels
  by default, and it can't decode APAC. Fix: `-map 0:a:0` = always take the first audio track (server + tab.py).
- **Steady-tempo playback (fix 1 for "my speeding up makes the tab sound bad"):** in the Sheet view, "Our tab"
  now uses alphaTab's own player: it plays the written tab at one tempo (the BPM in the header) with a guitar
  soundfont, and a cursor moves along the sheet. The rhythm was already counted in beats; only the old playback
  used my real (drifting) times. Timeline view still plays with my own timing, which is useful for comparing.
- Seen on my clip: tempo came out ~214 BPM, probably double the real ~107 (beat tracker counted eighths as beats).
  Next fix if it keeps happening: a tempo box or halve/double buttons.

## 2026-12-24: Percussive hits (slaps) + cleaner bars
- Problem (me): slaps on the guitar don't show up in the tab.
- **HPSS** (harmonic-percussive separation): in a spectrogram, a ringing note is a horizontal line (one pitch held
  over time), a slap is a vertical line (all pitches at one instant). Median-filtering along time vs along
  frequency splits the sound into a "notes" layer and a "hits" layer.
- Rule: hit = strong spike in the hits layer with no note starting there. If the spike is mostly percussion but
  Basic Pitch wrote a note anyway, that note is fake (the slap fooled it) -> replaced by the hit.
- **Tested on GuitarSet, where nobody slaps**: 14-40 false hits/minute; even with "did a new pitch start ringing?"
  ~9/minute. A real note Basic Pitch missed looks just like a slap. YourMT3+'s drum output: heard nothing.
  -> Same idea as the capo: the player turns on "Percussive hits" when the clip has them. Off = nothing changes.
  Extra filter: slaps sit on the beat (my 4 hits were all within 60 ms of a beat).
- Written as dead notes `x` on the low E, A, D strings (how tabs write slaps). Playback: a short noise thump.
- My clip: found all 4 slaps (1.74, 3.65, 5.97, 8.20 s), removed the 1 fake note.
- **Bars were a mess** (2/4, 5/4, 7/4...): (1) the tracker counted eighths as beats (214 BPM) -> above 180 BPM keep
  every other beat ("tempo folding"); (2) uneven playing made beat-1 guesses jump around -> one meter for the
  whole clip (3 or 4), anchored where it agrees with the most beat-1 guesses. Now: a pickup, then 4/4.
- Bug I made: the on-beat check used the folded beats, so slaps on the dropped half-beats vanished. Use all beats.

## 2026-12-24: First check against a real tab from a tutorial video
- Clip: 20 s of a tutorial video intro (open-position C major: Cmaj7, G6/B, Fmaj7, G, C), tab read off the screen
  (bars 2-10, 78 notes, `tabs/private/intro_tutorial.txt`, private).
- Scores (end-to-end = heard AND right string+fret): Fast 32%, Best 82%. Best + "hand starts at fret 0, stays" 94%;
  Fast + same hint 78%.
- **Why Fast failed (a cascade):** Basic Pitch heard a few junk notes that only fit high on the neck (a G5 at 11.8 s
  = fret 15). Jumping up to them from open position costs a lot, so the DP found it cheaper to play EVERYTHING at
  frets 7-10 (same pitches, other strings). The clip also starts mid-chord, so the first notes are quiet and the
  two-pass DP ignores them: nothing pins the hand low. A bigger height cost did NOT fix it (`tools/height_check.py`:
  Fast stays 32% even at 0.04, GuitarSet gets worse). The hand hint fixes it because it's real information.
- **"It sounds like it's hallucinating":** partly true. Best wrote 105 notes for 78 real ones. The extras:
  (1) ringing chord notes heard again as new plucks (bar 4: Fmaj7 rings while the high e is picked; ~10 extras),
  (2) slaps heard as low bass notes (~5; the Percussive switch caught 2-3 of the 5 slaps), (3) a few junk notes.
  The synth playback makes it sound worse: it re-plucks every note and can't let a chord ring like the player did.
- Lesson: one labeled clip already showed a failure the averages hide. More labeled clips = better defaults.

## 2026-12-24: Demo features: video + live fretboard + chord names, blue-burst look
- **Your video next to the tab.** On upload the server makes a small H.264 mp4 copy (any browser plays it), cut to
  the same start/end as the audio so the times line up. It's made with ffmpeg at the SAME time as the
  transcription (a background process), so it costs no extra wait. "Recording" now plays the video with sound;
  "Our tab" plays the video muted under the synth, so you can watch your hands against our tab.
- **Live fretboard.** Every frame: which notes are ringing (started less than 1.2 s ago and their string hasn't been
  played again) -> finger dots on a drawn neck (frets placed by the real 2^(-n/12) rule), older notes fade.
- **Chord names** (`chords.py`): per bar, count the note names played (the bass counts extra), try every chord
  recipe on every root (major, minor, 7, maj7, sus...), score = notes it explains - notes it doesn't - notes it
  needs that nobody played - a bit for fancy chords. Split a bar in two only if that fits clearly better.
  Rough: on the tutorial intro about half the bars match the real tab's names (Cmaj7, Fmaj7, G yes; G6/B came out
  Gadd9/B, almost the same notes).
- **Sheet cursor follows the recording.** alphaTab's own cursor only follows its own player, so we draw our own:
  recording time -> beat position (between the beat tracker's beats) -> the beat alphaTab drew there.
- **Pause bug** (Recording -> Our tab didn't stop the sound): the buttons flip first, then stop() asked "which
  player is running?" and got the NEW answer. Fix: remember the player at play() time (`mode`).
- **Cache bug** (Make tab "broken"): the browser kept an old app.js. Now `app.js?v=N` + no-cache headers.
- Look: blue burst (navy edges, brighter blue middle) fading into warm wood; puakenikeni flower logo.

## 2026-12-25: Full-song mode (any song in, not just covers)
- Why (me): niche songs have no guitar covers on YouTube, but the original recording always exists.
- Built: "Full song" switch = Demucs (6-stem model, has its own guitar track) pulls the guitar out of the band,
  then Best. Beat tracking still uses the full mix (drums make the beat easy to hear).
- Bug caught before it bit: Demucs names every output guitar.wav and the YourMT3+ cache is keyed by file name ->
  every song would have reused the first song's notes. Now <name>_guitar.wav.
- Measured (`tools/full_song_eval.py`; fake band mixes = GuitarSet guitar + a real song's band, equal loudness):

  | input | Fast F1 | Fast end-to-end | Best F1 | Best end-to-end |
  |---|---|---|---|---|
  | clean guitar | 79.0 | 57.4 | 87.8 | 81.8 |
  | guitar + band | 65.9 | 39.5 | 84.0 | 73.6 |
  | Demucs(guitar + band) | 76.0 | 52.1 | 83.9 | 75.0 |

  Kenneth 9 solo songs, Best: 78.7% without Demucs, 79.4% with (separation doesn't hurt solo guitar).
- Lesson: YourMT3+ was trained on full band recordings, so it already ignores most of the band by itself
  (84.0 vs 87.8 F1). Demucs mattered a lot for Basic Pitch (+10 F1) but only adds ~1.4 points for Best.
  Caveat: the fake mix is one accompaniment, acoustic guitar as loud as the band. In real songs the guitar is
  often quieter under vocals, where separation should matter more. Next check: real songs, by ear.

## 2026-12-25: Coldplay "Sparks" test: why strummed songs look messy
- Me: "it should separate the layers, the strumming and something in the background; it gets messy."
- Checked: YourMT3+ labels each note with an instrument. It already put the real bass and a bit of piano on their
  own labels (we drop those), and 385 notes on one guitar label. So the layers aren't separable by label.
- Built **Parts** (`layers.py`): strums = 3+ notes within 80 ms, line = single notes between. On GuitarSet's true
  notes, solos have 2% of notes in "strums", strumming accompaniment 69%: the rule works. The app shows
  Both / Strums / Single notes when a song has a real share of each. Sparks: 348 strum vs 16 line notes, so in
  that clip it's really one strummed guitar (down AND up strums: notes low->high then high->low).
- The real mess: every strum written as a 5-6 note column, and the same pitch changing string between strums.
  Tried **shape memory** two ways:
  1. after the DP, copy the held shape's spots: failed (tutorial 82 -> 76%; held shape got mixed into an
     impossible one when two strums already disagreed).
  2. inside the DP, a cost per note that's in both chords but moved (W_RESPOT): safe but small (Sparks flips
     44 -> 40, accuracy flat everywhere). Kept at 1.0.
  Most of the flips are real voicing changes (G-flat bass vs B-flat bass), not mistakes.
- Lesson: for strummed parts the problem is the PRESENTATION. Real tabs write strumming as chord names + strum
  rhythm. That's the Easy end of the difficulty slider (next).
- Also fixed: End = "30s" crashed the server (times now accept 30s; bad times give a clear message).

## 2026-12-26: impossible chord shapes, a nicer synth, PDF download
- Me: a G chord came out as 3-5-7-0-0-3 (low E to high e): sounds right, can't be played.
- Why: two holes. (1) A shape only had to fit in 5 frets; nobody counted fingers. That one needs a finger on
  fret 3 on BOTH sides of the 5 and 7, with open strings in between, so no barre. (2) Quiet notes are placed
  after the DP, one at a time, without checking the chord they land in.
- Fix: `fingers_ok(shape)`: each fretted note needs a finger, except notes on the lowest fret can share one
  barre (only if no open string sits between them). At most 4 fingers, and 4 fingers can't also stretch 5 frets.
  Chord shapes must pass it. A quiet note must fit its chord (free string, still holdable) or it's dropped:
  quiet + impossible = most likely a ghost. The screenshot chord now comes out as an open G with the extra A dropped.
- Cost: GuitarSet 54.0 -> 53.6% (noise), Kenneth 78.7% and tutorial 82.1% unchanged. Worth it: the tab is playable.
- Synth ("sounds retro"): same Karplus-Strong idea, made more guitar-like: softer pick (smoothed noise),
  pluck position (1/8 from the bridge, removes some overtones like a real pick), low notes ring longer than
  high ones, then a body filter (boosts around 100/210/420 Hz like a wooden box) and a little room echo.
- Downloads: PDF button (alphaTab's print page -> "Save as PDF"). The Guitar Pro file opens in free apps
  (MuseScore, TuxGuitar) and Songsterr.
- Follow-up (same night): the G chord came back on the 60 s run. Reason: YourMT3+ gives EVERY note velocity 127,
  so "quiet note" rules never fire on Best. The real hole was the fallback: a chord with no holdable shape was
  laid out note by note (two notes stacked on one string). Now `playable_part` drops the one note whose removal
  leaves the easiest shape, preferring a note that's doubled in the chord (G2 D3 G3 A3 B3 G4 -> drop the
  middle G -> 3-x-0-2-0-3, a normal Gadd9). Accuracy flat (GuitarSet 53.5%, Kenneth/tutorial unchanged).
- `tools/playable_check.py`: counts unholdable chords and fast big jumps. fnapQeE2oHo 60 s: 0 unholdable,
  2 jumps up to frets 14-17 (notes up to G#5 that only exist that high). Couldn't check by eye: that video is
  filmed from inside the guitar. Could be real high notes or harmonics; left alone. Sparks, y_O3, YiC3: all clean.

## 2026-12-26: hammer-ons and pull-offs
- Me: this song has lots of hammer-ons; the tab tries to "replace the hammer-on noise with other notes" so it
  sounds wonky.
- A hammer-on: pick a note, then slam another finger down on the SAME string without picking (0h2 = open, then
  fret 2). Pull-off is the reverse (2p0). The second note has no pick attack and it cuts the first note off.
- Checked first: in the 60 s clip there were 25 quick (<0.25 s) small (1-4 semitone) steps between single notes,
  and the picker already put 20 of them on one string. So the notes were mostly right; the SOUND was wrong:
  our synth picked every note fresh and let the old one keep ringing on top.
- Tried: a DP cost for putting such a pair on two strings (W_LEGATO). GuitarSet solos 52.3 -> 50.6%: real
  players cross strings on quick runs too. Removed.
- Built: `tab.legato(notes, spots)` marks note i as "h"/"p" when it follows note i-1 on the same string, quick,
  small step, no chord around. App: synth stops the old note on a string when a new one starts (every note,
  like a real string), hammered notes play softer without the pick click; timeline shows a small h/p; the
  Sheet and Guitar Pro file get real H/P slurs (alphaTex `{h}` on the first note). fnapQeE2oHo 60 s: 15
  hammer-ons, 5 pull-offs (e.g. 0h2h4 on the G string).
- Not done: the .txt download doesn't write 3h5 (it's a time grid); hammer-on pairs YourMT3+ hears as one note
  are still missing.

## 2026-12-27: strums that sound like strums
- Me: make the tab playback sound like real strumming.
- A strum is a sweep: a downstrum hits low E first, an upstrum high e first, ~10-20 ms apart per string.
  YourMT3+'s note times keep that order (Sparks: strums spread ~30 ms).
- `layers.strum_directions`: sign of the time-vs-string covariance -> "d"/"u". Checked against the beat:
  on the beat 33 down / 2 up, on the "and" 40 up / 1 down. Matches how people strum (down-up-down-up).
- Sheet + Guitar Pro: brush arrows (alphaTex `{bd}`/`{bu}`), and alphaTab's own player sweeps the strings.
  Timeline synth: strum notes re-timed 14 ms apart in their direction, up strums lighter.
- Also checked: no Claude/OpenAI/any AI API anywhere in the code. Every model runs on the laptop.

## 2026-12-27: slides (parked, negative result)
- Labels for free: GuitarSet has a pitch curve per string (hexaphonic pickup). Two back-to-back notes on one
  string = a SLIDE if the curve glides steadily through the in-between pitches, a hammer/pull if it jumps
  (e.g. slide 49.2 -> 49.4 -> 50.1 -> 50.7 -> 51.0; hammer 45.2 -> 48.3). Dev: 7,328 legato pairs, 1,501 slides.
  First version of the label counted pluck wobble as gliding (44% "slides"); fixed by requiring a steady run.
- Detector from the MIC audio only: energy at the in-between pitches just before note B (CQT, 3 bins/semitone).
  Test player 04: precision 22%, recall 58%, F1 32% vs 29% for "call everything a slide". Doesn't work: other
  strings ringing at those pitches swamp the small glide.
- Parked for the internship push (downloadable repo first). Next try if revisited: train a small classifier on
  these 7k labels (pitch-curve features from the mic, e.g. pYIN around the onset), `tools/slide_eval.py`.

## 2026-12-27: making it downloadable
- Goal (me): people can clone it from GitHub and try it; it should be clear it's mine (internship applications).
- **License:** without one, nobody may legally reuse code even if it's public. MIT = anyone can use/copy it,
  but must keep the copyright line "Copyright (c) 2026 Nathan Sun". That's the credit.
- **Reproducible setup:** the 4 environments were built by hand. Now `requirements/*.txt` pins every package
  (`pip freeze`), and `setup.sh` rebuilds each environment, downloads YourMT3+'s code + its one checkpoint from
  Hugging Face (checked: our copy was unmodified, all 97 .py files match), and triggers the Beat This! and
  Demucs model downloads. `run.sh` starts the server and opens the browser.
- **Test like a stranger:** clone into an empty folder, run setup.sh from zero, make a tab. (A setup that only
  works on the machine that wrote it is the classic way these fail.)

## Dec 27: Redesign: why the app looked "vibe coded", and the fix
- **What made it look generated:** too many effects all at once: glowing dots, gradient backgrounds, a fake wood grain, 3 fonts (a condensed display font, Inter and a monospace font) and 5+ accent colors. Each one alone is fine; together they compete, and nothing stands out.
- **The fix is subtraction.** Took discipline from Linear (flat dark panels with 1-pixel faint borders, pill-shaped grey buttons, one font) and a music feel from Moises (a big *light-weight* headline, one bright color only on the main button). Kept my navy and the puakenikeni flower.
- **One accent rule:** amber now means only "do this / playing now": the Make tab button, play button, playback cursor, lit finger dots. Green/red/grey stay because they carry meaning (scoring).
- **Hide the rarely used:** "Lowest fret you press", "Hand stays there" and "Percussive hits" moved under *More options*. The main row is just capo, start/end, full song, Make tab.
- **Design tokens:** all colors live as CSS variables at the top of `style.css` (`--bg`, `--surface`, `--ink`, `--accent`...), so a color is changed in one place.
- Sheet (alphaTab) now draws light-on-navy and uses Inter; the PDF switches back to black on white for printing.

## Dec 27: Why the Percussive switch missed slaps
- **Problem (me):** sometimes it misses slaps.
- **Diagnosis** (`tools/hit_check.py` lists every percussive spike and which rule dropped it): the miss was never "too quiet". The listener (YourMT3+) **hears the slap as a note** (a lone low note like G3 or B2), and the old rule only believed the thump if it was louder than the ringing guitar (ratio ≥ 1). On my Dec 24 clip, the slap at 8.20 s became a fake G3.
- **Fix:** one lone low note (G3 or lower) at a thump with ratio ≥ 0.2 = the slap fooled the listener -> write a hit, drop the note. Chords at a thump stay notes (strums have a sharp attack too).
- **Cost check on GuitarSet** (nobody slaps, so every hit is fake; `tools/hit_rules_eval.py`): 10.0 -> 11.2 fake hits/min. Result: my clip 3/4 -> 4/4 slaps; tutorial intro 2/5 -> 3/5.
- **Tried and rejected:** allowing hits on the "and" between beats doubles the fakes (10 -> 20/min); even only for very strong spikes it caught no real slap. The 2 slaps still missed in the tutorial land half a beat off AND on top of a chord, so the audio alone can't tell them from a strum.
- Lesson: measure *why* a detector misses before loosening it: the obvious knob (the loudness cutoff) wasn't the problem at all.

## Dec 30: The web app redesign
- **3D guitar** (`web/static/guitar3d.js`, three.js): no downloaded model. The body is an outline pushed into a solid, and the burst is a picture painted on it. Drag to spin it, click a string to pluck it.
- **Window light is a projected picture.** The lamp shines through an image of a window frame and palm leaves, like a slide projector. The dark bars fall on the wall and the guitar the way real sun would.
- **No hard lines between sections:** both walls fade into the same dark navy the tab section starts with, so scrolling feels like one page. The fade uses several uneven steps, because a plain two-color fade shows a visible edge where it starts.
- **The tab sits on paper:** navy ink on cream is easier to read than light text on blue, and it looks like real sheet music.
- **Only controls get an outline.** If it has a border you can click it; if it's just text, you can't. Before, both looked the same.
- **Two colors with jobs:** navy for the pages, brown only for real wood (the wall and the fretboard). Cream marks "do this" and "playing now".
- **Photo rights:** the repo is public, so every picture in it needs a license. Both wood photos are CC0 (free for any use). The flower is a drawing until I have a photo I'm allowed to share.

## Dec 30: Why "works on my Mac" wasn't enough
- **What happened:** installing from a fresh copy on Linux failed at the first step. My version list was saved from a Mac, and Basic Pitch uses a different engine on each system: Apple's CoreML on a Mac, TensorFlow 2.15 on Linux. TensorFlow 2.15 needs older numpy and protobuf than the Mac list asks for, so no set of versions could satisfy both.
- **Fix:** a second list for Linux (`requirements/main-linux.txt`), and `setup.sh` picks the right one.
- **The hidden download:** on Linux, PyTorch comes with Nvidia graphics card libraries by default, about 5 GB in each environment. The app only uses the CPU, so setup now asks for the small CPU build.
- **Pin what you download:** setup used the newest copy of Beat This! together with a checksum of today's copy, so it would have broken the next time its author changed anything. Now it asks for one exact version. Same for YourMT3+.
- Lesson: the only real install test is a fresh copy on a machine that isn't yours.
