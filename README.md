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
            -> Basic Pitch (Spotify's neural net) -> notes (pitch + timing)
            -> every (string, fret) each note could be played at
            -> dynamic programming (Viterbi) -> the least-effort fingering for the whole song
            -> ASCII tab
```

A pitch tells you *what* note was played but not *where* on the neck. G3 can be played in 4 different places that all sound the same. Choosing positions is an optimization problem: each move between notes has a **cost** (fret jumps, strings crossed, how high up the neck), and a DP finds the sequence with the lowest total cost. It plans the whole phrase at once instead of picking note by note, so it keeps the hand in one position when later notes need to be up the neck.

`python viz.py` writes `viz.html`, which charts the hand's path for the naive "lowest fret" rule, the DP and a real human tab, so you can see the difference.

## Evaluation

`python eval.py` scores the fret assignment against [GuitarSet](https://guitarset.weebly.com/), 360 recordings where every note's true string is known: what % of notes we place on the same string and fret as the real guitarist.

| method | solo | comp | all |
|---|---|---|---|
| naive (lowest fret) | 32.5% | 52.0% | 46.7% |
| DP, first hand-picked weights | 36.4% | 58.4% | 52.4% |
| DP, weights tuned on dev | 44.0% | 72.3% | 64.6% |
| DP + chord shapes and hand span | 43.9% | 81.6% | 71.3% |
| + weights learned on train split | 45.3% | 81.7% | 71.8% |
| + hand reach window (positions) | 53.3% | 83.2% | 75.0% |

Honest version, **leave-one-player-out cross-validation** (train on 4 guitarists, test on the 5th):

| method | mean ± spread across players |
|---|---|
| DP, weights learned on the other players | 71.4% ± 7.5% |
| BiLSTM neural net (`neural.py`) | 76.9% ± 2.6% |
| NN + DP hybrid (`tab.py --nn`) | 79.8% ± 2.7% |

On **real audio** (`python audio_eval.py`: GuitarSet mic recordings -> Basic Pitch -> string picking, dev players):

| | result |
|---|---|
| | Basic Pitch defaults | tuned (`audio_eval.py tune`) |
|---|---|---|
| Basic Pitch: precision / recall / F1 | 83.8% / 67.5% / 74.8% | 80.3% / 75.3% / 77.7% |
| string+fret right, of notes heard correctly (DP / hybrid) | 67.2% / 74.9% | 66.0% / 74.5% |
| end-to-end: all real notes heard AND placed right (DP / hybrid) | 45.6% / 50.6% | **50.0% / 56.1%** |

Dev set (players 00-04, 53,761 notes). Player 05 is held out as the test set. To get the labels:
```
mkdir -p data/guitarset && cd data/guitarset
curl -L -o annotation.zip "https://zenodo.org/records/3371780/files/annotation.zip?download=1" && unzip annotation.zip
```

## Setup

```
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install yt-dlp ffmpeg
```

## Status

- [x] Audio -> notes with Basic Pitch
- [x] One command from a YouTube link to a tab
- [x] DP fret assignment with a hand-built cost function
- [x] Track hand position + hand-span cost
- [x] Chords as one hand shape (one note per string, limited span)
- [ ] Clean up noisy notes
- [x] Evaluate against human tabs (GuitarSet)
- [x] Learn the cost weights from data (`tune.py`)
- [ ] Web app

Learning notes for every concept along the way: [`docs/journal.md`](docs/journal.md).
