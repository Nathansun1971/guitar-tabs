"""One consistent scoreboard for every string picker, with the current code (night plan step 17).

python final_eval.py   -> GuitarSet players 00-04, strict: each fold tests a new player AND new songs.
  string pickers: DP | DP x timbre | hybrid (NN + DP) | hybrid x timbre
  inputs: true notes (string+fret accuracy) and Basic Pitch notes from mic audio (end-to-end + tab F1)
NN recipe = the app's: capo copies + Basic Pitch's messy notes. Timbre = harmonic recipe classifier (timbre.py).
"""
import glob
import os
import statistics
import torch
import neural
import tab
import timbre
from audio_eval import MIC_DIR, match, noisy_example, raw_output, tab_f1
from eval import TEST_PLAYER, load_truth

dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
player = lambda f: os.path.basename(f)[:2]
wav = lambda f: os.path.join(MIC_DIR, os.path.basename(f)[:-5] + "_mic.wav")
truths = {f: load_truth(f) for f in paths}
heard = {f: tab.notes_from_raw(*raw_output(wav(f)), with_amp=True) for f in paths}
tfeats = {f: timbre.recording_features(f) for f in paths}

METHODS = ("DP", "DP x timbre", "hybrid", "hybrid x timbre", "light hybrid x timbre")
NN_SETTINGS = dict(hidden=128, dropout=0.4)  # best strict NN recipe (journal)
LIGHT = 0.3  # NN weight in "light hybrid": p_nn ** 0.3, so it nudges instead of steering
true_acc = {m: {p: [0, 0] for p in dev} for m in METHODS}
e2e = {m: {p: [0, 0, 0] for p in dev} for m in METHODS}  # right, heard, real


def soften(p, w):
    out = []
    for q in p:
        q = [x ** w for x in q]
        z = sum(q) or 1e-9
        out.append([x / z for x in q])
    return out


def combine(a, b):
    if a is None:
        return b
    out = []
    for p, q in zip(a, b):
        z = sum(x * y for x, y in zip(p, q)) or 1e-9
        out.append([x * y / z for x, y in zip(p, q)])
    return out


for held in dev:
    for g in "123":
        torch.manual_seed(0)
        tr = [f for f in paths if player(f) != held and song(f) != g]
        test = [f for f in paths if player(f) == held and song(f) == g]
        tm = timbre.train([tfeats[f] for f in tr])
        data = neural.augmented(tr) + [noisy_example(truths[f], [(t, m) for t, m, _ in heard[f]]) for f in tr if heard[f]]
        nn_model = neural.train(data, **NN_SETTINGS)
        for f in test:
            truth = truths[f]
            # true notes
            notes = [(t, m) for t, m, _ in truth]
            x, mask, _ = tfeats[f]
            pt = timbre.probs(tm, x, mask).tolist()
            pn = neural.string_probs(nn_model, notes)
            for m, pr in (("DP", None), ("DP x timbre", pt), ("hybrid", pn), ("hybrid x timbre", combine(pn, pt)),
                          ("light hybrid x timbre", combine(soften(pn, LIGHT), pt))):
                spots = [s for grp in tab.assign(notes, pr) for _, s in grp]
                true_acc[m][held][0] += sum(p == h for p, (_, _, h) in zip(spots, truth))
                true_acc[m][held][1] += len(truth)
            # Basic Pitch notes, as the app does it (two-pass DP)
            na = heard[f]
            notes = [(t, m) for t, m, _ in na]
            amps = [a for *_, a in na]
            pairs = match(truth, notes)
            pt = timbre.audio_probs(tm, wav(f), notes)
            pn = neural.string_probs(nn_model, notes) if notes else []
            for m, pr in (("DP", None), ("DP x timbre", pt), ("hybrid", pn), ("hybrid x timbre", combine(pn, pt)),
                          ("light hybrid x timbre", combine(soften(pn, LIGHT), pt) if notes else [])):
                spots = tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY, pr) if notes else []
                e2e[m][held][0] += sum(spots[j] == truth[i][2] for i, j in pairs.items())
                e2e[m][held][1] += len(notes)
                e2e[m][held][2] += len(truth)
    print(f"held-out {held}: " + "  ".join(f"{m} {v[held][0] / v[held][1]:.1%}" for m, v in true_acc.items()), flush=True)

print(f"\n{'method':22} {'true notes':>16} {'end-to-end (BP)':>17} {'tab F1 (BP)':>14}")
for m in METHODS:
    acc = [a / n for a, n in true_acc[m].values()]
    e = [r / n for r, _, n in e2e[m].values()]
    f = [tab_f1(r, h, n) for r, h, n in e2e[m].values()]
    print(f"{m:22} {statistics.mean(acc):7.1%} ± {statistics.stdev(acc):4.1%} {statistics.mean(e):9.1%} ± {statistics.stdev(e):4.1%}"
          f" {statistics.mean(f):7.1%} ± {statistics.stdev(f):4.1%}")
print("strict: every number is a new player AND new songs. mean ± spread across the 5 players.")
