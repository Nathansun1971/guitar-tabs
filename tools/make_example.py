"""Build the example song that the web app's "Try the example" button opens (web/static/example/).

    .venv/bin/python tools/make_example.py

Greensleeves (traditional, public domain), so it can live in the repo. Only the listening step is skipped: the
notes are typed in below with slightly uneven timing, like a person playing. The strings, rhythm, chords and sheet
come from the same code as a real recording. The audio is a synthesized guitar (Karplus-Strong), not a recording.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
import wave
from fractions import Fraction as F

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import chords
import notation
import rhythm
import tab

OUT = os.path.join(ROOT, "web/static/example")
BEAT = 60 / 132
SR = 44100
# (chord, melody as (beat in the bar, midi)); one bar = 3 beats
VERSE = [("Am", [(0, 60), (2, 62)]), ("Am", [(0, 64), (1.5, 65), (2, 64)]),
         ("G", [(0, 62), (2, 59)]), ("G", [(0, 55), (1.5, 57), (2, 59)]),
         ("Am", [(0, 60), (2, 57)]), ("Am", [(0, 57), (1.5, 56), (2, 57)]),
         ("E", [(0, 59), (2, 56)]), ("E", [(0, 52), (2, 57)]),
         ("Am", [(0, 60), (2, 62)]), ("Am", [(0, 64), (1.5, 65), (2, 64)]),
         ("G", [(0, 62), (2, 59)]), ("G", [(0, 55), (1.5, 57), (2, 59)]),
         ("Am", [(0, 60), (1.5, 59), (2, 57)]), ("E", [(0, 56), (1.5, 54), (2, 56)]),
         ("Am", [(0, 57), (2, 60)]), ("Am", [(0, 57)])]
CHORUS = [("C", [(0, 67)]), ("C", [(0, 67), (1.5, 66), (2, 64)]),
          ("G", [(0, 62), (2, 59)]), ("G", [(0, 55), (1.5, 57), (2, 59)]),
          ("Am", [(0, 60), (2, 57)]), ("Am", [(0, 57), (1.5, 56), (2, 57)]),
          ("E", [(0, 59), (2, 56)]), ("E", [(0, 52)]),
          ("C", [(0, 67)]), ("C", [(0, 67), (1.5, 66), (2, 64)]),
          ("G", [(0, 62), (2, 59)]), ("G", [(0, 55), (1.5, 57), (2, 59)]),
          ("Am", [(0, 60), (1.5, 59), (2, 57)]), ("E", [(0, 56), (1.5, 54), (2, 56)]),
          ("Am", [(0, 57), (2, 60)]), ("Am", [(0, 57)])]
BASS = {"Am": 45, "G": 43, "E": 40, "C": 48}
FILL = {"Am": 52, "G": 50, "E": 47, "C": 55}


def pluck(midi, seconds=2.2):
    """Karplus-Strong: noise in a short feedback loop, the same idea as pluck() in app.js."""
    n, total = round(SR / (440 * 2 ** ((midi - 69) / 12))), int(SR * seconds)
    ring = np.convolve(np.random.default_rng(midi).uniform(-1, 1, n), [.25, .5, .25], "same")
    ring -= np.roll(ring, max(1, n // 8))
    out = np.empty(total + n)
    for k in range(0, total, n):
        out[k:k + n] = ring
        ring = 0.4985 * (ring + np.roll(ring, -1))
    return out[:total] * np.minimum(1, (total - np.arange(total)) / 4000)


def main():
    rng = random.Random(4)
    written = {(0, 57): .8}  # the pickup note before bar 1
    for b, (chord, melody) in enumerate(VERSE + CHORUS):
        for at, midi in melody:
            written[(b * 3 + 1 + at, midi)] = 1.0
        written.setdefault((b * 3 + 1, BASS[chord]), .8)
        if not any(at == 1 for at, _ in melody):
            written.setdefault((b * 3 + 2, FILL[chord]), .55)
    n_beats = 3 * len(VERSE + CHORUS) + 1
    beats = [round(.35 + k * BEAT, 3) for k in range(n_beats + 1)]
    swing = {p: rng.gauss(0, .012) for p in sorted({p for p, _ in written})}
    swing[0] = .01  # a first note ahead of the first beat would add an empty beat in front
    played = sorted((round(beats[0] + p * BEAT + swing[p], 3), m, v) for (p, m), v in written.items())
    notes = [(t, m) for t, m, _ in played]

    spots = tab.assign_two_pass(notes, [90] * len(notes), tab.STRONG_VELOCITY, None, (0, None))
    groups = tab.group_notes(notes)
    pos, used, _ = rhythm.quantize([notes[g[0]][0] for g in groups], beats)
    snapped = {k: p for g, p in zip(groups, pos) for k in g}
    down = beats[1::3]
    bars = notation.bars_from(int(max(pos)) + 1, used, down)
    named = chords.name_chords([(snapped[i], m) for i, (_, m) in enumerate(notes)], bars)
    title = "Greensleeves"
    tex = notation.alphatex([(snapped[i], *spots[i]) for i in snapped if spots[i]], used, down, 132,
                            title=title, chords=dict(named))
    seconds = lambda p: round(rhythm.to_seconds([p], used)[0], 3)
    columns = [[spots[i] for i in g if spots[i]] for g in groups]
    body = {"id": "example", "example": True, "title": title, "audio": "example/greensleeves.m4a", "video": None,
            "capo": 0, "quality": "best", "full_song": False, "bpm": 132,
            "notes": [{"i": i, "t": t, "midi": m, "string": spots[i][0], "fret": spots[i][1], "layer": "line",
                       "pos": str(snapped[i]), "ts": seconds(snapped[i])} for i, (t, m) in enumerate(notes) if spots[i]],
            "text": "\n\n".join(tab.render(columns[k:k + 32]) for k in range(0, len(columns), 32)),
            "beats": beats, "downbeats": down, "beats_used": [round(b, 4) for b in used],
            "alphatex": tex, "texes": {"both": tex},
            "chords": [{"pos": str(p), "ts": seconds(p), "name": n} for p, n in named]}
    os.makedirs(OUT, exist_ok=True)
    json.dump(body, open(os.path.join(OUT, "greensleeves.json"), "w"), separators=(",", ":"))

    mix = np.zeros(int(SR * (played[-1][0] + 3)))
    for t, m, v in played:
        p, k = pluck(m) * v, int(t * SR)
        mix[k:k + len(p)] += p[:len(mix) - k]
    mix = (mix / np.abs(mix).max() * .8 * 32767).astype("<i2")
    with tempfile.TemporaryDirectory() as d:
        with wave.open(f"{d}/a.wav", "wb") as w:
            w.setparams((1, 2, SR, 0, "NONE", ""))
            w.writeframes(mix.tobytes())
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{d}/a.wav", "-af", "lowpass=5500,aecho=.9:.5:37|61:.15|.1",
                        "-ar", "32000", "-b:a", "56k", "-movflags", "+faststart", f"{OUT}/greensleeves.m4a"], check=True)
    print(tab.render(columns[:32]))
    print([n for _, n in named], len(notes), "notes")


if __name__ == "__main__":
    main()
