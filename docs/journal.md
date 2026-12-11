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
