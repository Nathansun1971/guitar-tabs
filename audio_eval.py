"""End-to-end check on real audio: GuitarSet's microphone recordings -> Basic Pitch -> string picking.

python audio_eval.py        -> (1) does Basic Pitch hear the right notes?  (2) how do the string pickers do on its notes?
python audio_eval.py tune   -> search Basic Pitch's settings (tune on players 00-03, check on 04)
python audio_eval.py compare -> Basic Pitch vs YourMT3+ on progression 3 (needs tools/ymt3_transcribe.py output)
python audio_eval.py techs   -> whole pipeline on Guitar-TECHS (electric guitar, player + songs nobody trained on)

Only dev players (00-04). Basic Pitch's raw output (before it decides on notes) is cached in data/guitarset/bp_raw/,
so trying new settings takes seconds instead of re-running the neural net. Notes come from tab.notes_from_raw,
the same code tab.py uses on YouTube audio.
The NN is scored leave-one-player-out (trained on the other 4 players' clean labels), same as neural.py.
"""
import csv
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


def raw_output(wav, cache_dir=RAW_DIR):
    """Basic Pitch's raw grids for one wav (frames, onsets), cached as .npz."""
    out = os.path.join(cache_dir, os.path.basename(wav)[:-4] + ".npz")
    if not os.path.exists(out):
        import contextlib, io
        from basic_pitch.inference import predict
        with contextlib.redirect_stdout(io.StringIO()):
            raw, _, _ = predict(wav)
        os.makedirs(cache_dir, exist_ok=True)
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


def tab_f1(right, n_heard, n_real):
    """Note-level tab F1 (what papers like TART report): a note counts only if onset, pitch AND string/fret are
    right. Like our end-to-end score, but also punishes fake notes."""
    return 2 * right / max(1, n_heard + n_real)


assert tab_f1(5, 10, 10) == 0.5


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


TECHS_DIR = "data/guitar-techs/P3_music"  # Guitar-TECHS (ICASSP 2025, CC BY 4.0): a player and songs no model trained on
TECHS_STRINGS = "EADGBe"  # its MIDI has one track per string, named like this


def load_techs(midi_path):
    """Guitar-TECHS per-string MIDI -> time-sorted (time, midi, (string, fret)), like eval.load_truth."""
    import pretty_midi
    notes = []
    for ins in pretty_midi.PrettyMIDI(midi_path).instruments:
        s = TECHS_STRINGS.index(ins.name.strip())
        notes += [(n.start, n.pitch, (s, n.pitch - tab.OPEN_STRINGS[s])) for n in ins.notes]
    return sorted(n for n in notes if n[2] in tab.positions(n[1]))


def techs(listeners):
    """Whole pipeline on Guitar-TECHS mic audio (amp + mic, electric guitar). NN = the saved model
    (trained on GuitarSet players 00-04), so everything here is new player, new songs, new guitar."""
    import neural
    model = neural.load_model()
    tracks = sorted(glob.glob(os.path.join(TECHS_DIR, "midi", "*.mid")))
    n_real = n_heard = 0
    print(f"{'listener':12} {'precision':>9} {'recall':>7} {'F1':>6}   string+fret on heard notes: {'DP':>6} {'hybrid':>7}"
          f"   end-to-end: {'DP':>6} {'hybrid':>7}")
    # stage 2 on the true notes first: how the string pickers do with a perfect listener
    right = {"DP": 0, "hybrid": 0}
    for t in tracks:
        truth = load_techs(t)
        notes = [(a, m) for a, m, _ in truth]
        n_real += len(truth)
        for m, pr in (("DP", None), ("hybrid", neural.string_probs(model, notes))):
            spots = [s for g in tab.assign(notes, pr) for _, s in g]
            right[m] += sum(p == h for p, (_, _, h) in zip(spots, truth))
    print(f"{'(perfect)':12} {'':>9} {'':>7} {'':>6}   {'':>27} {right['DP'] / n_real:6.1%} {right['hybrid'] / n_real:7.1%}"
          f"   {right['DP'] / n_real:>18.1%} {right['hybrid'] / n_real:7.1%}")
    for name, listen in listeners.items():
        hits = heard = 0
        ok = {"DP": 0, "hybrid": 0}
        for t in tracks:
            truth = load_techs(t)
            notes = listen(t.replace("/midi/midi_", "/audio/micamp/micamp_").replace(".mid", ".wav"))
            if notes is None:
                break
            pairs = match(truth, notes)
            hits += len(pairs)
            heard += len(notes)
            steps = tab.group_notes(notes)
            for m, pr in (("DP", None), ("hybrid", neural.string_probs(model, notes))):
                spot = {i: s for g, group in zip(steps, tab.assign(notes, pr)) for i, (_, s) in zip(g, group)}
                ok[m] += sum(spot.get(j) == truth[i][2] for i, j in pairs.items())
        else:
            p, r, f = f1(hits, heard, n_real)
            print(f"{name:12} {p:9.1%} {r:7.1%} {f:6.1%}   {'':>27} {ok['DP'] / max(1, hits):6.1%} {ok['hybrid'] / max(1, hits):7.1%}"
                  f"   {ok['DP'] / n_real:>18.1%} {ok['hybrid'] / n_real:7.1%}   tab F1 {tab_f1(ok['DP'], heard, n_real):.1%}"
                  f" / {tab_f1(ok['hybrid'], heard, n_real):.1%}", flush=True)
            continue
        print(f"{name:12} (no notes yet)")
    print(f"\n{len(tracks)} excerpts, {n_real} real notes. (perfect) = string pickers given the true notes."
          "\ntab F1 = DP / hybrid, note-level (onset + pitch + string all right; fake notes count against it)")


def noisy_example(truth, notes):
    """Training example from Basic Pitch's notes instead of the perfect ones: each heard note that matches a
    real note gets the real string as its label; ghost notes stay in as context but have no label (-100)."""
    import torch
    import neural
    y = [-100] * len(notes)
    for i, j in match(truth, notes).items():
        y[j] = truth[i][2][0]
    return neural.featurize_notes(notes) + (torch.tensor(y),)


def noisy_experiment(recs, dev):
    """Does training the string NN on Basic Pitch's messy notes (plus the clean ones) help on real audio?
    Strict: test on a new player AND new songs (progression groups), end-to-end on Basic Pitch notes."""
    import neural
    prog = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
    paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
    items = [(f, player, truth, tab.notes_from_raw(*raw)) for f, (player, truth, raw) in zip(paths, recs)]
    clean = {f: neural.featurize(f) for f, *_ in items}
    noisy = {f: noisy_example(truth, notes) for f, _, truth, notes in items if notes}
    res = {k: [0, 0] for k in ("DP", "hybrid, trained clean", "hybrid, trained clean+noisy")}
    per_player = {k: {p: [0, 0] for p in dev} for k in res}
    for held in dev:
        for g in "123":
            tr = [f for f, player, *_ in items if player != held and prog(f) != g]
            test = [x for x in items if x[1] == held and prog(x[0]) == g]
            models = {"hybrid, trained clean": neural.train([clean[f] for f in tr]),
                      "hybrid, trained clean+noisy": neural.train([clean[f] for f in tr] + [noisy[f] for f in tr if f in noisy])}
            for f, player, truth, notes in test:
                pairs = match(truth, notes)
                steps = tab.group_notes(notes)
                for k in res:
                    pr = None if k == "DP" else neural.string_probs(models[k], notes)
                    spot = {i: s for g2, group in zip(steps, tab.assign(notes, pr)) for i, (_, s) in zip(g2, group)}
                    ok = sum(spot.get(j) == truth[i][2] for i, j in pairs.items())
                    per_player[k][held][0] += ok
                    per_player[k][held][1] += len(truth)
        print(f"held-out {held}: " + "   ".join(f"{k} {v[held][0] / v[held][1]:.1%}" for k, v in per_player.items()),
              flush=True)
    for k, v in per_player.items():
        accs = [a / n for a, n in v.values()]
        print(f"{k:28} end-to-end {statistics.mean(accs):.1%} ± {statistics.stdev(accs):.1%}  (new player AND new songs)")


YMT3_DIR = "data/guitarset/ymt3"  # YourMT3+ notes, made by tools/ymt3_transcribe.py


def ymt3_notes(name):
    """YourMT3+ notes for one recording -> time-sorted (start_s, midi), playable on guitar only."""
    with open(os.path.join(YMT3_DIR, name + "_mic.csv")) as f:
        return tab.drop_unison_repeats(sorted((float(t), int(p)) for t, p, prog in csv.reader(f)
                                              if tab.positions(int(p)) and 24 <= int(prog) <= 31))


def compare(recs, dev):
    """Basic Pitch vs YourMT3+ on GuitarSet progression 3 (YourMT3+'s default model never trained on it).
    Stage 2 NN is trained on the other players' progressions 1-2 only (new player AND new songs)."""
    import neural
    prog = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
    paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
    test = [(f, r) for f, r in zip(paths, recs) if prog(f) == "3"]
    missing = [f for f, _ in test if not os.path.exists(os.path.join(YMT3_DIR, os.path.basename(f)[:-5] + "_mic.csv"))]
    if missing:
        sys.exit(f"{len(missing)} recordings have no YourMT3+ notes yet; run tools/ymt3_transcribe.py first")
    n_real = sum(len(r[1]) for _, r in test)
    listeners = {"Basic Pitch": lambda f, r: tab.notes_from_raw(*r[2]),
                 "YourMT3+": lambda f, r: ymt3_notes(os.path.basename(f)[:-5])}
    nn = {held: neural.train([neural.featurize(f) for f in paths if os.path.basename(f)[:2] != held and prog(f) != "3"])
          for held in dev}
    print(f"{len(test)} recordings (progression 3, players {', '.join(dev)}), {n_real} real notes\n")
    print(f"{'listener':12} {'precision':>9} {'recall':>7} {'F1':>6}   end-to-end: {'DP':>6} {'hybrid':>7}")
    for name, listen in listeners.items():
        right = heard = 0
        e2e = {"DP": 0, "hybrid": 0}
        for f, (player, truth, _) in test:
            notes = listen(f, (player, truth, _))
            pairs = match(truth, notes)
            right += len(pairs)
            heard += len(notes)
            steps = tab.group_notes(notes)
            for m, pr in (("DP", None), ("hybrid", neural.string_probs(nn[player], notes))):
                spot = {i: s for g, group in zip(steps, tab.assign(notes, pr)) for i, (_, s) in zip(g, group)}
                e2e[m] += sum(spot.get(j) == truth[i][2] for i, j in pairs.items())
        p, r, f1_ = f1(right, heard, n_real)
        print(f"{name:12} {p:9.1%} {r:7.1%} {f1_:6.1%}               {e2e['DP'] / n_real:6.1%} {e2e['hybrid'] / n_real:7.1%}"
              f"   tab F1 {tab_f1(e2e['DP'], heard, n_real):.1%} / {tab_f1(e2e['hybrid'], heard, n_real):.1%}", flush=True)
    print("\nend-to-end = % of ALL real notes heard AND put on the right string+fret")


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
    if sys.argv[1:] == ["techs"]:
        def ymt3_techs(wav):
            f = os.path.join("data/guitar-techs/ymt3_micamp", os.path.basename(wav)[:-4] + ".csv")
            if not os.path.exists(f):
                return None
            with open(f) as fh:
                return sorted((float(t), int(p)) for t, p, prog in csv.reader(fh) if tab.positions(int(p)) and 24 <= int(prog) <= 31)
        techs({"Basic Pitch": lambda wav: tab.notes_from_raw(*raw_output(wav, "data/guitar-techs/bp_raw")),
               "YourMT3+": ymt3_techs})
        sys.exit()
    if sys.argv[1:] == ["noisy"]:
        noisy_experiment(recs, dev)
        sys.exit()
    if sys.argv[1:] == ["compare"]:
        compare(recs, dev)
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
