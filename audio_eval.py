"""End-to-end check on real audio: GuitarSet's microphone recordings -> Basic Pitch -> string picking.

python audio_eval.py   -> (1) does Basic Pitch hear the right notes?  (2) how do the string pickers do on its notes?

Only dev players (00-04). Basic Pitch output is cached in data/guitarset/bp/ so re-runs take seconds.
The NN is scored leave-one-player-out (trained on the other 4 players' clean labels), same as neural.py.
"""
import csv
import glob
import os
import statistics
import tab
from eval import TEST_PLAYER, load_truth

MIC_DIR = "data/guitarset/mic"
BP_DIR = "data/guitarset/bp"
ONSET_TOL = 0.05  # a heard note counts if its start is within 50 ms of the real one (the standard tolerance)


def bp_notes(wav, model):
    """Basic Pitch on one wav -> [(start, midi, amplitude 0-1)], cached as CSV."""
    out = os.path.join(BP_DIR, os.path.basename(wav)[:-4] + ".csv")
    if not os.path.exists(out):
        import contextlib, io
        from basic_pitch.inference import predict
        with contextlib.redirect_stdout(io.StringIO()):
            _, _, events = predict(wav, model)
        os.makedirs(BP_DIR, exist_ok=True)
        with open(out, "w", newline="") as f:
            csv.writer(f).writerows((s, p, a) for s, _, p, a, _ in events)
    with open(out) as f:
        return sorted((float(s), int(p), float(a)) for s, p, a in csv.reader(f))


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


if __name__ == "__main__":
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model
    import neural

    dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
    recs = []  # (player, truth, basic pitch notes)
    bp_model = None
    for path in sorted(glob.glob("data/guitarset/*.jams")):
        player, name = os.path.basename(path)[:2], os.path.basename(path)[:-5]
        wav = os.path.join(MIC_DIR, name + "_mic.wav")
        if player not in dev or not os.path.exists(wav) or not load_truth(path):
            continue
        if bp_model is None and not os.path.exists(os.path.join(BP_DIR, name + "_mic.csv")):
            print("running Basic Pitch on the recordings (first time only, a few minutes)...", flush=True)
            bp_model = Model(ICASSP_2022_MODEL_PATH)
        recs.append((player, load_truth(path), bp_notes(wav, bp_model or ICASSP_2022_MODEL_PATH)))
    n_real = sum(len(t) for _, t, _ in recs)
    print(f"{len(recs)} recordings, {n_real} real notes\n")

    # (1) stage 1: does Basic Pitch hear the right notes? At several loudness cutoffs (tab.py uses 60).
    print("STAGE 1: Basic Pitch vs the real notes (right pitch, start within 50 ms)")
    print(f"{'min velocity':>12} {'heard':>7} {'precision':>10} {'recall':>8} {'F1':>6}")
    for vmin in (0, 30, 45, 60, 75, 90):
        right = heard = 0
        for _, truth, bp in recs:
            notes = [(s, p) for s, p, a in bp if round(127 * a) >= vmin]
            right += len(match(truth, notes))
            heard += len(notes)
        p, r, f = f1(right, heard, n_real)
        print(f"{vmin:>12} {heard:>7} {p:>10.1%} {r:>8.1%} {f:>6.1%}", flush=True)
    print("precision = % of heard notes that are real; recall = % of real notes that were heard\n")

    # (2) stage 2 on Basic Pitch's notes: of the real notes it heard correctly, did we pick the right string?
    nn_models = {}
    for held in dev:
        train = [neural.featurize(f) for f in sorted(glob.glob("data/guitarset/*.jams"))
                 if os.path.basename(f)[:2] in set(dev) - {held} and load_truth(f)]
        nn_models[held] = neural.train(train)
    methods = ("naive", "DP", "hybrid")
    by_player = {m: {p: [0, 0] for p in dev} for m in methods}
    end_to_end = {m: 0 for m in methods}
    for player, truth, bp in recs:
        notes = [(s, p) for s, p, a in bp if round(127 * a) >= tab.MIN_VELOCITY]
        pairs = match(truth, notes)
        spots = {
            "naive": {i: tab.pick_lowest(tab.positions(m)) for i, (_, m) in enumerate(notes) if tab.positions(m)},
            "DP": {},
            "hybrid": {},
        }
        probs = neural.string_probs(nn_models[player], notes)
        for name, pr in (("DP", None), ("hybrid", probs)):
            steps = tab.group_notes(notes)
            for g, group in zip(steps, tab.assign(notes, pr)):
                for i, (_, spot) in zip(g, group):
                    spots[name][i] = spot
        for m in methods:
            ok = sum(spots[m].get(j) == truth[i][2] for i, j in pairs.items())
            by_player[m][player][0] += ok
            by_player[m][player][1] += len(pairs)
            end_to_end[m] += ok

    print("STAGE 2 on Basic Pitch's notes (velocity >= 60): right string+fret, of the real notes heard correctly")
    print(f"{'method':8} " + " ".join(f"{p:>6}" for p in dev) + f" {'mean ± spread':>15} {'end-to-end':>11}")
    for m in methods:
        accs = [r / t for r, t in by_player[m].values()]
        print(f"{m:8} " + " ".join(f"{a:6.1%}" for a in accs)
              + f" {statistics.mean(accs):>8.1%} ± {statistics.stdev(accs):.1%} {end_to_end[m] / n_real:>11.1%}")
    print("end-to-end = % of ALL real notes that were heard AND put on the right string+fret")
