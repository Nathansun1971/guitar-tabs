# Guitar Tab Generator

**by Nathan Sun** · turn a guitar recording into a tab you can actually play.

Paste a YouTube link, drop in a recording or record yourself. About a minute later you get a real tab: the notes,
**which string and fret** a hand would use (picked by an optimizer, the core of this project), the rhythm, chord
names, hammer-ons/pull-offs and strum directions, with playback, a live fretboard and Guitar Pro / PDF export.

![The app: a generated tab with rhythm, chord names and H/P marks](showcase/app-sheet.png)

![How it works](showcase/pipeline.svg)

**Accuracy:** 79% of notes come out heard AND on the exact string + fret on 9 real YouTube covers (checked against
the players' own tabs), 86% with video hand tracking. Details under [Results](#results).

## Try it (Mac; Linux should work, Windows via WSL)

```
brew install python@3.11 ffmpeg yt-dlp
git clone https://github.com/Nathansun1971/guitar-tabs.git
cd guitar-tabs
./setup.sh     # one time: builds the environments, downloads the models (~4 GB, 10-20 min)
./run.sh       # opens http://127.0.0.1:8000
```

Everything runs on your own computer; no account, no cloud AI. A 30 s clip takes about a minute on an M-series Mac.

**Get the latest version** (I keep improving it):

```
git pull
./setup.sh     # a couple of minutes when the models are already downloaded
```

## Command line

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

## Web app

`./run.sh` (or `.venv/bin/python web/server.py`), then open http://127.0.0.1:8000.
- **In:** a recording (also iPhone videos), a YouTube link, or the Record button. Optional: capo, start/end,
  "lowest fret you press" (a hint for the optimizer), Full song (Demucs pulls the guitar out of a band),
  percussive hits (slaps written as x).
- **Sheet view:** a real tab with rhythm (Beat This! finds the beat, `rhythm.py` snaps notes), chord names,
  H/P slurs and strum arrows, drawn by alphaTab. Download Guitar Pro (opens in MuseScore / TuxGuitar) or PDF.
- **Timeline view:** every note where it was heard; play the recording (or your uploaded video) or a synthesized
  guitar, slow down, loop, watch the live fretboard. Paste the real tab to score ours: green = right spot,
  red = right note on the wrong string, gray = not in the real tab.
- **Parts:** songs that mix strumming and picked lines can show one at a time.

## Credits

Built on open models and libraries, each under its own license:
[YourMT3+](https://huggingface.co/spaces/mimbres/YourMT3) (note transcription, Apache-2.0),
[Demucs](https://github.com/facebookresearch/demucs) (source separation, MIT),
[Beat This!](https://github.com/CPJKU/beat_this) (beat tracking, MIT),
[Basic Pitch](https://github.com/spotify/basic-pitch) (fast listener, Apache-2.0),
[alphaTab](https://www.alphatab.net) (tab rendering + player, MPL-2.0),
[MediaPipe](https://developers.google.com/mediapipe) (hand tracking experiments).
Training and test data: [GuitarSet](https://guitarset.weebly.com) (CC BY 4.0), EGDB, Guitar-TECHS.
The fingering optimizer, timbre model, rhythm quantizer, chord namer, technique detection, evaluation and
web app are this project's own work. Code was written with an AI pair programmer (Claude Code); the approach,
experiments and decisions are mine. License: MIT (see `LICENSE`).

## Status

- [x] Audio -> notes (Basic Pitch, then YourMT3+), guitar separation (Demucs)
- [x] Fingering optimizer: DP with hand position, reach, chord shapes a hand can hold
- [x] Hear the string from the sound (timbre model)
- [x] Evaluation against human tabs (GuitarSet, real YouTube covers)
- [x] Rhythm, chord names, hammer-ons/pull-offs, strum direction
- [x] Web app with playback, live fretboard, Guitar Pro / PDF export
- [x] Video hand tracking as a hint (experiments in `tools/`)
- [ ] Slides (labels built from GuitarSet; first detector didn't work), harmonics
- [ ] Difficulty slider (easy chord-shape version), edit mode

Learning notes for every concept along the way: [`docs/journal.md`](docs/journal.md).
