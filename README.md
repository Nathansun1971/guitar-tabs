# Guitar Tab Generator

Give it a YouTube link (or an audio file) of someone playing guitar, and it writes out a guitar tab you can learn from.

```
python tab.py "https://www.youtube.com/watch?v=4UDgixtR8Ac" --start 0 --length 15
```
```
e|-----5---15-------14-14----------10---5-3-3-5-15----14---
B|-3-3---8-------------------------------------------------
G|------------14-14-------14----------7------------14------
D|---------------------------12-12-------------------------
...
```

## How it works

```
YouTube URL -> yt-dlp/ffmpeg -> audio clip
            -> (--separate) Demucs: keep only the guitar from a band recording
            -> listener: Basic Pitch (default, fast) or YourMT3+ (--listener ymt3, much more accurate) -> notes
            -> every (string, fret) each note could be played at
            -> (--timbre) each note's overtone "recipe" -> how likely each string is
            -> dynamic programming (Viterbi) -> the least-effort fingering for the whole song
            -> ASCII tab
```

`--best` = YourMT3+ + timbre: tries to match where the original player played (most accurate on our tests, slower).
The default gives the easiest playable positions.

A pitch tells you *what* note was played but not *where* on the neck. G3 can be played in 4 different places that
all sound the same. Choosing positions is an optimization problem: each move between notes has a **cost** (fret
jumps, strings crossed, hand stretch, very high frets), and a DP finds the sequence with the lowest total cost. It
plans the whole phrase at once instead of picking note by note. Thick and thin strings also *sound* slightly
different at the same pitch (timbre), so a small classifier listens to each note's overtones and adds its opinion
as one more cost.

`python viz.py` writes `viz.html`, which charts the hand's path for the naive "lowest fret" rule, the DP and a real
human tab.

## Results

All numbers are **strict**: tested on a guitarist AND songs the model never saw (GuitarSet, players 00-04;
player 05 is kept untouched as the final test). "End-to-end" = % of all real notes that were heard AND put on the
right string+fret.

**Full pipeline** (`python tools/best_pipeline.py`, GuitarSet progression 3, which no model trained on):

| listener | string picker | end-to-end | tab F1 |
|---|---|---|---|
| Basic Pitch | DP | 52.1% | 53.5% |
| Basic Pitch | DP × timbre | 60.7% | 62.3% |
| YourMT3+ | DP | 65.5% | 65.5% |
| **YourMT3+** | **DP × timbre** | **73.7%** | **73.7%** |

**Listeners** (`python audio_eval.py compare`, same recordings): Basic Pitch F1 77.4%, YourMT3+ F1 86.5%.

**String pickers given the true notes** (`python final_eval.py`):

| method | true notes | end-to-end (Basic Pitch) |
|---|---|---|
| naive (lowest fret) | 46.7% | |
| DP (hand-built costs) | 76.1% ± 6.1 | 53.1% |
| **DP × timbre** | **87.2% ± 2.9** | **64.0%** |
| BiLSTM NN + DP (`--nn`) | 77.7% ± 4.8 | 54.7% |
| NN (light) + DP × timbre | 85.3% ± 3.5 | 62.1% |

**A different guitar** (Guitar-TECHS player 3: electric, new player, new songs): DP 56.5% → DP × timbre 70.5% on
true notes, with timbre trained on GuitarSet + Guitar-TECHS players 1-2 + EGDB (3 amp tones). Everything drops on a
new source; more varied training data keeps helping.

**Video (planned):** `python tools/video_oracle.py` simulates a camera that knows roughly where the fretting hand
is. With ±2 frets of tracking error it lifts the DP from 76.7% to 86.2% (GuitarSet) and 56.5% to 68.2% (new
guitar), and it stacks with timbre (70.9% → 76.1% on the new guitar).

**Band recordings:** on fake band mixes with known guitar notes, Basic Pitch F1 drops 79.0% → 65.9%; Demucs
separation first (`--separate`) brings it back to 76.5%, and it does no harm on solo guitar.

To get the labels:
```
mkdir -p data/guitarset && cd data/guitarset
curl -L -o annotation.zip "https://zenodo.org/records/3371780/files/annotation.zip?download=1" && unzip annotation.zip
```

## Web app (local)
```
.venv/bin/python web/server.py
```
Then open http://127.0.0.1:8000. Drop in a recording or paste a YouTube link, set the capo, pick Fast (Basic Pitch) or
Best (YourMT3+ + timbre). The Sheet view shows a real tab with rhythm (beats found by Beat This!, notes snapped to the beat by `rhythm.py`, drawn by alphaTab), with optional standard notation and a Guitar Pro download. The Timeline view draws every note at the time it was heard;
play it back (the recording, or the tab on a synthesized guitar), slow down and loop. Paste the real tab to score it: notes turn green (right spot),
red (right note, wrong spot) or gray (not in the real tab). Runs only on your machine.

## Setup

```
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install yt-dlp ffmpeg
```
YourMT3+ and Demucs each live in their own venv under `third_party/` (see `tools/ymt3_transcribe.py`).
Beat tracking (bar lines in the web app) uses [Beat This!](https://github.com/CPJKU/beat_this) in its own venv:
`python3.11 -m venv third_party/beat-venv && third_party/beat-venv/bin/pip install "beat_this @ https://github.com/CPJKU/beat_this/archive/main.zip" soundfile`.
Without it the app falls back to a seconds grid.

## Status

- [x] Audio -> notes with Basic Pitch
- [x] One command from a YouTube link to a tab
- [x] DP fret assignment with a hand-built cost function
- [x] Track hand position + hand-span cost
- [x] Chords as one hand shape (one note per string, limited span)
- [x] Better listener (YourMT3+) and guitar separation (Demucs)
- [x] Hear the string from the sound (timbre)
- [ ] Clean up noisy notes (rules failed; a better listener helped instead)
- [x] Evaluate against human tabs (GuitarSet)
- [x] Learn the cost weights from data (`tune.py`)
- [x] Neural string picker (`neural.py`)
- [ ] More training data (DadaGP, GOAT requested)
- [ ] Web app

Learning notes for every concept along the way: [`docs/journal.md`](docs/journal.md).
