"""False alarms of percussion.find_hits on GuitarSet (nobody hits the guitar there, so every hit is wrong),
and how many REAL notes the "fake note" rule would delete. GuitarSet dev mic audio, Basic Pitch notes.
    .venv/bin/python tools/percussion_eval.py
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import percussion
import tab
from audio_eval import MIC_DIR, match, raw_output
from eval import TEST_PLAYER, load_truth

files = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] != TEST_PLAYER][::5]  # every 5th
grid = [(s, r) for s in (6, 9, 12, 15) for r in (0.1, 0.15, 0.25, 0.4)]
stats = {g: {"comp": [0, 0, 0], "solo": [0, 0, 0]} for g in grid}  # hits, real notes deleted, minutes
for f in files:
    name = os.path.basename(f)[:-5]
    wav = os.path.join(MIC_DIR, name + "_mic.wav")
    notes = tab.notes_from_raw(*raw_output(wav), with_amp=True)
    truth = load_truth(f)
    real = set(match(truth, [(t, m) for t, m, _ in notes]).values())  # our notes that are real
    sp = percussion.spikes(wav)
    minutes = (max(t for t, *_ in truth) if truth else 0) / 60
    style = name.split("_")[-1]
    for s, r in grid:
        percussion.spikes = lambda w, sp=sp: sp  # reuse the analysis for every threshold
        hits, fake = percussion.find_hits(wav, notes, s, r)
        st = stats[(s, r)][style]
        st[0] += len(hits)
        st[1] += len(fake & real)
        st[2] += minutes
    print(name, flush=True) if False else None
print(f"{len(files)} GuitarSet recordings (no hits in them: every hit found is a false alarm)\n")
print(f"{'strength':>9} {'ratio':>6} {'false hits/min comp':>20} {'solo':>6} {'real notes deleted':>19}")
for (s, r), st in stats.items():
    c, so = st["comp"], st["solo"]
    print(f"{s:>9} {r:>6} {c[0] / c[2]:>20.2f} {so[0] / so[2]:>6.2f} {c[1] + so[1]:>19}")
