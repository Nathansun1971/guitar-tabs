"""Upper bound for the video idea: if a camera told the DP roughly where the fretting hand is, how much better
would string+fret picking get? "Oracle" hint = the real player's average fretted position over a window around
each note (what hand tracking could estimate). Extra DP cost: W_VIDEO * |shape's lowest fret - hint| (open strings
are free: the hand doesn't have to move to play them). True notes, no timbre, no NN.
  .venv/bin/python tools/video_oracle.py   (noisy rows: mean of 5 random draws, ± = half the range)
"""
import glob
import os
import random
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
from audio_eval import TECHS_DIR, load_techs
from eval import load_truth

WINDOW = 2.0  # seconds: video gives a smooth, coarse position, not note-exact


NOISE = 0.0  # frets: std of tracking error, one random offset per WINDOW (camera error drifts slowly)
SEED = 0


def hints(truth):
    """Per note: mean fret of the player's fretted notes within +-WINDOW/2 (None if only open strings),
    plus tracking error (one Gaussian offset per window-sized chunk of time)."""
    rng = random.Random(SEED)
    offsets = {}
    out = []
    for t, _, _ in truth:
        near = [f for u, _, (_, f) in truth if abs(u - t) <= WINDOW / 2 and f > 0]
        chunk = int(t // WINDOW)
        if chunk not in offsets:
            offsets[chunk] = rng.gauss(0, NOISE) if NOISE else 0.0
        out.append(sum(near) / len(near) + offsets[chunk] if near else None)
    return out


def accuracy(sets, w_video):
    ok = n = 0
    for truth in sets:
        notes = [(t, m) for t, m, _ in truth]
        steps = tab.group_notes(notes)
        h = hints(truth)

        def video_cost(k, shape):
            hint = h[steps[k][0]]
            fretted = [f for _, f in shape if f > 0]
            return 0 if hint is None or not fretted else w_video * abs(min(fretted) - hint)
        path = tab.best_path([tab.shapes([notes[i][1] for i in g]) for g in steps], video_cost if w_video else None)
        spots = [s for shape in path for s in shape]
        ok += sum(p == hh for p, (_, _, hh) in zip(spots, truth))
        n += len(truth)
    return ok / n


sets = {
    "GuitarSet dev (players 00-04)": [load_truth(f) for f in sorted(glob.glob("data/guitarset/0[0-4]_*.jams")) if load_truth(f)],
    "Guitar-TECHS P3 (new guitar)": [load_techs(f) for f in sorted(glob.glob(TECHS_DIR + "/midi/*.mid"))],
}
for noise in (0.0, 2.0, 4.0):
    NOISE = noise
    seeds = range(5) if noise else range(1)  # one random draw of tracking error can swing results ~5 points
    for name, s in sets.items():
        row = []
        for w in (0, 0.2, 0.5, 1):
            accs = []
            for SEED in seeds:
                accs.append(accuracy(s, w))
            row.append(f"W_VIDEO={w}: {sum(accs) / len(accs):.1%}" + (f" (±{(max(accs) - min(accs)) / 2:.1%})" if len(accs) > 1 else ""))
        print(f"tracking error ±{noise:.0f} frets  {name:30} " + "   ".join(row), flush=True)
