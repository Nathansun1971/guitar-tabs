"""End-to-end check on real audio: GuitarSet's microphone recordings -> Basic Pitch -> string picking.

python audio_eval.py        -> (1) does Basic Pitch hear the right notes?  (2) how do the string pickers do on its notes?
python audio_eval.py tune   -> search Basic Pitch's settings (tune on players 00-03, check on 04)

Only dev players (00-04). Basic Pitch's raw output (before it decides on notes) is cached in data/guitarset/bp_raw/,
so trying new settings takes seconds instead of re-running the neural net. Notes come from tab.notes_from_raw,
the same code tab.py uses on YouTube audio.
The NN is scored leave-one-player-out (trained on the other 4 players' clean labels), same as neural.py.
"""
import glob
import itertools
import os
import statistics
import sys
import numpy as np
import tab
from eval import TEST_PLAYER, load_truth

MIC_DIR = "data/guitarset/mic"
RAW_DIR = "data/guitarset/bp_raw"
ONSET_TOL = 0.05  # a heard note counts if its start is within 50 ms of the real one (the standard tolerance)


def raw_output(wav):
    """Basic Pitch's raw grids for one wav (frames, onsets), cached as .npz."""
    out = os.path.join(RAW_DIR, os.path.basename(wav)[:-4] + ".npz")
    if not os.path.exists(out):
        import contextlib, io
        from basic_pitch.inference import predict
        with contextlib.redirect_stdout(io.StringIO()):
            raw, _, _ = predict(wav)
        os.makedirs(RAW_DIR, exist_ok=True)
        np.savez_compressed(out, note=raw["note"].astype(np.float16), onset=raw["onset"].astype(np.float16))
    d = np.load(out)
    return d["note"].astype(np.float32), d["onset"].astype(np.float32)


def match(truth, heard):
    """Pair each real note with at most one heard note: same pitch, start within ONSET_TOL.
    -> {truth index: heard index}"""
    pairs, used = {}, set()
    for i, (t, m, _) in enumerate(truth):
        best = None
        for j, (s, p) in enumerate(heard):
            if s > t + ONSET_TOL:
                break  # heard is time-sorted
            if p == m and j not in used and abs(s - t) <= ONSET_TOL and (best is None or abs(s - t) < abs(heard[best][0] - t)):
                best = j
        if best is not None:
            pairs[i] = best
            used.add(best)
    return pairs


assert match([(1.0, 55, None), (2.0, 57, None)], [(1.02, 55), (1.5, 60), (2.2, 57)]) == {0: 0}  # 2.2 s is too late


def f1(right, n_heard, n_real):
    p, r = right / max(1, n_heard), right / max(1, n_real)
    return p, r, 2 * p * r / max(1e-9, p + r)


def stage1(recs):
    """-> (precision, recall, F1, notes heard) with the current tab.* settings, over recordings."""
    right = heard = 0
    for _, truth, raw in recs:
        notes = tab.notes_from_raw(*raw)
        right += len(match(truth, notes))
        heard += len(notes)
    return f1(right, heard, sum(len(t) for _, t, _ in recs)) + (heard,)


SETTINGS = ("ONSET_THRESH", "FRAME_THRESH", "MIN_NOTE_LEN", "MIN_VELOCITY")


def show(name):
    return "  ".join(f"{k}={getattr(tab, k)}" for k in SETTINGS) + f"  ({name})"


def tune(recs):
    """Grid search on F1. Train = players 00-03, check = 04 (never used to choose)."""
    train = [r for r in recs if r[0] != "04"]
    val = [r for r in recs if r[0] == "04"]
    grid = {"ONSET_THRESH": (0.3, 0.4, 0.5, 0.6, 0.7), "FRAME_THRESH": (0.2, 0.3, 0.4, 0.5),
            "MIN_NOTE_LEN": (3, 6, 11), "MIN_VELOCITY": (0, 30, 45, 60)}
    default = [getattr(tab, k) for k in SETTINGS]
    results = []
    for combo in itertools.product(*grid.values()):
        for k, v in zip(SETTINGS, combo):
            setattr(tab, k, v)
        results.append((stage1(train)[2], combo))
    results.sort(reverse=True)
    print("best 5 on train (players 00-03), with their score on player 04:")
    for score, combo in [(None, default)] + results[:5]:
        for k, v in zip(SETTINGS, combo):
            setattr(tab, k, v)
        tp, tr, tf, _ = stage1(train)
        vp, vr, vf, _ = stage1(val)
        print(f"  {show('current' if score is None else 'candidate')}\n"
              f"      train P {tp:.1%} R {tr:.1%} F1 {tf:.1%}   player 04: P {vp:.1%} R {vr:.1%} F1 {vf:.1%}",
              flush=True)


if __name__ == "__main__":
    import neural

    dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
    recs = []  # (player, truth, Basic Pitch raw output)
    for path in sorted(glob.glob("data/guitarset/*.jams")):
        player, name = os.path.basename(path)[:2], os.path.basename(path)[:-5]
        wav = os.path.join(MIC_DIR, name + "_mic.wav")
        if player in dev and os.path.exists(wav) and load_truth(path):
            recs.append((player, load_truth(path), raw_output(wav)))
    n_real = sum(len(t) for _, t, _ in recs)
    print(f"{len(recs)} recordings, {n_real} real notes\n")
    if sys.argv[1:] == ["tune"]:
        tune(recs)
        sys.exit()

    # (1) stage 1: does Basic Pitch hear the right notes?
    p, r, f, heard = stage1(recs)
    print(f"STAGE 1: Basic Pitch vs the real notes (right pitch, start within 50 ms)\n  {show('tab.py')}")
    print(f"  heard {heard}   precision {p:.1%}   recall {r:.1%}   F1 {f:.1%}")
    print("  precision = % of heard notes that are real; recall = % of real notes that were heard\n", flush=True)

    # (2) stage 2 on Basic Pitch's notes: of the real notes it heard correctly, did we pick the right string?
    nn_models = {}
    for held in dev:
        train = [neural.featurize(f) for f in sorted(glob.glob("data/guitarset/*.jams"))
                 if os.path.basename(f)[:2] in set(dev) - {held} and load_truth(f)]
        nn_models[held] = neural.train(train)
    methods = ("naive", "DP", "hybrid")
    by_player = {m: {p: [0, 0] for p in dev} for m in methods}
    end_to_end = {m: 0 for m in methods}
    for player, truth, raw in recs:
        notes = tab.notes_from_raw(*raw)
        pairs = match(truth, notes)
        spots = {"naive": {i: tab.pick_lowest(tab.positions(m)) for i, (_, m) in enumerate(notes)}, "DP": {}, "hybrid": {}}
        probs = neural.string_probs(nn_models[player], notes)
        steps = tab.group_notes(notes)
        for name, pr in (("DP", None), ("hybrid", probs)):
            for g, group in zip(steps, tab.assign(notes, pr)):
                for i, (_, spot) in zip(g, group):
                    spots[name][i] = spot
        for m in methods:
            ok = sum(spots[m].get(j) == truth[i][2] for i, j in pairs.items())
            by_player[m][player][0] += ok
            by_player[m][player][1] += len(pairs)
            end_to_end[m] += ok

    print("STAGE 2 on Basic Pitch's notes: right string+fret, of the real notes heard correctly")
    print(f"{'method':8} " + " ".join(f"{p:>6}" for p in dev) + f" {'mean ± spread':>15} {'end-to-end':>11}")
    for m in methods:
        accs = [r / t for r, t in by_player[m].values()]
        print(f"{m:8} " + " ".join(f"{a:6.1%}" for a in accs)
              + f" {statistics.mean(accs):>8.1%} ± {statistics.stdev(accs):.1%} {end_to_end[m] / n_real:>11.1%}")
    print("end-to-end = % of ALL real notes that were heard AND put on the right string+fret")
