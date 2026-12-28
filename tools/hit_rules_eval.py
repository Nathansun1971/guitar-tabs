"""Cost of looser Percussive-hit rules, in false hits per minute on GuitarSet (nobody hits the guitar there, so every
hit is wrong). Uses the true beats (players recorded to a click) for the on-beat check, Basic Pitch notes.
    .venv/bin/python tools/hit_rules_eval.py
"""
import glob
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import percussion
import tab
from audio_eval import MIC_DIR, match, raw_output
from eval import TEST_PLAYER, load_truth
from beat_eval import truth as true_beats

VARIANTS = {"now": (None, None)}
VARIANTS |= {f"+ lone low note <={m} ratio>={r}": ((m, r), None) for m in (52, 55) for r in (0.15, 0.2, 0.3)}
VARIANTS |= {f"+ the 'and' if strength>={e}": (None, e) for e in (15, 17, 20)}
VARIANTS |= {"+ lone low <=55 0.2 + 'and' >=17": ((55, 0.2), 17)}
files = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] != TEST_PLAYER][::5]
count = {v: {"comp": 0, "solo": 0} for v in VARIANTS}
lost = {v: 0 for v in VARIANTS}  # real notes deleted as 'fake'
minutes = {"comp": 0, "solo": 0}
for f in files:
    name = os.path.basename(f)[:-5]
    wav = os.path.join(MIC_DIR, name + "_mic.wav")
    notes = tab.notes_from_raw(*raw_output(wav), with_amp=True)
    real = set(match(load_truth(f), [(t, m) for t, m, _ in notes]).values())
    beats = true_beats(f)[0]
    sp = percussion.spikes(wav)
    percussion.spikes = lambda w, sp=sp: sp  # one analysis per file, reused for every rule
    style = name.split("_")[-1]
    minutes[style] += (notes[-1][0] if notes else 0) / 60
    for v, (r, e) in VARIANTS.items():
        hits, fake = percussion.find_hits(wav, notes, beats=beats, lone_low=r, eighth_strength=e)
        count[v][style] += len(hits)
        lost[v] += len(fake & real)
print(f"{len(files)} GuitarSet recordings, {minutes['comp']:.1f} + {minutes['solo']:.1f} min\n")
print(f"{'rule':34} {'false hits/min comp':>20} {'solo':>6} {'real notes deleted':>19}")
for v, c in count.items():
    print(f"{v:34} {c['comp'] / minutes['comp']:>20.2f} {c['solo'] / minutes['solo']:>6.2f} {lost[v]:>19}")
