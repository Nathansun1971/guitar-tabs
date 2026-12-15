"""How well does rhythm.quantize snap notes to the right beat slot?
GuitarSet has exact beats and note times but no written rhythm, so:
  1. Synthetic: random but realistic rhythms (straight or swung songs, 5% fills in the other feel), played with human timing noise
     (25 ms, from GuitarSet) and beat-tracker noise (15 ms). Known answer -> % of notes on the exact right slot.
     Weights are tuned on one set of songs (seed 0) and reported on a different set (seed 1).
  2. GuitarSet sanity check (true beats): do swung genres (Jazz) get more triplet beats than straight ones?
  3. GuitarSet: do Beat This! beats give the same snapped note times as the true beats?
    .venv/bin/python tools/rhythm_eval.py
"""
import glob
import itertools
import json
import os
import random
import sys
from fractions import Fraction as F

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rhythm
import tab
from beat_eval import truth
from eval import TEST_PLAYER, load_truth

STRAIGHT = [([0], 3), ([0, F(1, 2)], 4), ([F(1, 2)], 1), ([0, F(1, 4), F(1, 2), F(3, 4)], 2), ([0, F(1, 2), F(3, 4)], 1.5),
            ([0, F(1, 4), F(1, 2)], 1), ([0, F(3, 4)], 0.5), ([], 0.5)]
SWING = [([0], 2), ([0, F(2, 3)], 4), ([0, F(1, 3), F(2, 3)], 2), ([F(2, 3)], 1), ([], 0.5)]


def song(rng, swing, measures=8):
    """-> (true beat times, played onset times, true positions in beats)"""
    bpm = rng.uniform(70, 150)
    L, t, beats = 60 / bpm, 0.5, []
    for _ in range(measures * 4 + 1):
        beats.append(t)
        L *= 1 + rng.gauss(0, 0.01)  # tempo drifts a little
        t += L
    pos = []
    for i in range(measures * 4):
        pats = SWING if swing != (rng.random() < 0.05) else STRAIGHT  # 5% of beats are fills in the other feel
        p = rng.choices([p for p, _ in pats], [w for _, w in pats])[0]
        pos += [i + f for f in p]
    times = [beats[int(p)] + float(p - int(p)) * (beats[int(p) + 1] - beats[int(p)]) for p in pos]
    played = [x + rng.gauss(0, 0.025) for x in times]
    order = np.argsort(played)  # big noise can swap two notes; keep labels with their notes
    return beats, [played[k] for k in order], [pos[k] for k in order]


def songs(seed, n=300):
    rng = random.Random(seed)
    return [(song(rng, swing=rng.random() < 0.25), rng) for _ in range(n)]


def accuracy(data, fixed_k=None):
    hit = tot = 0
    for (beats, played, pos), rng in data:
        noisy = [b + rng.gauss(0, 0.015) for b in beats]  # beat tracker error
        if fixed_k:
            b = rhythm.extend_beats(noisy, played[0], played[-1])
            q = []
            for t in played:
                i = int(np.searchsorted(b, t, side="right") - 1)
                q.append(F(i) + F(round((t - b[i]) / (b[i + 1] - b[i]) * fixed_k), fixed_k))
        else:
            q, b, _ = rhythm.quantize(played, noisy)
        shift = int(np.argmin([abs(x - noisy[0]) for x in b]))  # beats added in front of the song
        hit += sum(a - shift == p for a, p in zip(q, pos))
        tot += len(pos)
    return hit / tot


def synthetic():
    train, test = songs(0), songs(1)
    print("1. Synthetic songs (25% swung), % notes on the exact right slot")
    for k, name in ((2, "always nearest 8th"), (4, "always nearest 16th"), (12, "nearest 16th or triplet (1/12 grid)")):
        print(f"   {name:38} {accuracy(test, fixed_k=k):.1%}")
    print(f"   {'DP, starting weights':38} {accuracy(test):.1%}")
    best = (0, None)
    for c2, c3, c4, sw in itertools.product((0.25, 0.5, 1), (0.25, 0.5, 1, 2), (0.5, 1, 1.5, 2.5), (0, 1, 2, 3, 5)):
        rhythm.COMPLEXITY.update({2: c2, 3: c3, 4: c4})
        rhythm.W_SWITCH = sw
        a = accuracy(train)
        if a > best[0]:
            best = (a, (c2, c3, c4, sw))
    c2, c3, c4, sw = best[1]
    rhythm.COMPLEXITY.update({2: c2, 3: c3, 4: c4})
    rhythm.W_SWITCH = sw
    print(f"   {'DP, tuned on other songs':38} {accuracy(test):.1%}   (8th {c2}, triplet {c3}, 16th {c4}, switch {sw})")
    rhythm.W_SWITCH = 0
    print(f"   {'  same, no switch cost':38} {accuracy(test):.1%}")
    rhythm.W_SWITCH = sw


def guitarset():
    files = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] != TEST_PLAYER]
    trip, agree, tot = {}, 0, 0
    for f in files:
        name = os.path.basename(f)[:-5]
        beats, _, _ = truth(f)
        notes = sorted((t, m) for t, m, _ in load_truth(f))
        onsets = [notes[g[0]][0] for g in tab.group_notes(notes)]
        q, b, ks = rhythm.quantize(onsets, beats)
        style = name.split("_")[1].split("-")[0][:-1]
        trip.setdefault(style, []).extend(k == 3 for k in ks if k is not None)
        cache = f"data/guitarset/beats/{name}_mic.json"
        bt = json.load(open(cache))["beats"] if os.path.exists(cache) else []
        if len(bt) > 2:
            q2, b2, _ = rhythm.quantize(onsets, bt)
            agree += sum(abs(x - y) < 0.04 for x, y in zip(rhythm.to_seconds(q, b), rhythm.to_seconds(q2, b2)))
            tot += len(onsets)
    print("\n2. GuitarSet (true beats): share of beats split into triplets, by style")
    print("   " + "  ".join(f"{k} {np.mean(v):.0%}" for k, v in sorted(trip.items())))
    print(f"\n3. GuitarSet: Beat This! beats vs true beats give the same snapped time (±40 ms): {agree / tot:.1%} of notes")


if __name__ == "__main__":
    synthetic()
    guitarset()
