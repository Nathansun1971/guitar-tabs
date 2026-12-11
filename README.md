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
- [ ] Track hand position + hand-span cost
- [ ] Clean up noisy notes; group chords
- [ ] Evaluate against human tabs (GuitarSet), then learn the cost weights
- [ ] Web app

Learning notes for every concept along the way: [`docs/journal.md`](docs/journal.md).
