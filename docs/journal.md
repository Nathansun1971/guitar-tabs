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
