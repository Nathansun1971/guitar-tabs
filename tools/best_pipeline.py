"""Best pipeline so far, fair test: GuitarSet progression 3 (YourMT3+ never trained on it), each player held out.
Listener (Basic Pitch | YourMT3+) x string picker (DP | DP x timbre). Timbre trains on the other players'
progressions 1-2 only, so the test is new player AND new songs for it too.
  .venv/bin/python tools/best_pipeline.py
"""
import glob
import os
import statistics
import sys
import torch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
import timbre
from audio_eval import MIC_DIR, match, raw_output, tab_f1, ymt3_notes
from eval import TEST_PLAYER, load_truth

dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
player = lambda f: os.path.basename(f)[:2]
wav = lambda f: os.path.join(MIC_DIR, os.path.basename(f)[:-5] + "_mic.wav")
listeners = {
    "Basic Pitch": lambda f: tab.notes_from_raw(*raw_output(wav(f)), with_amp=True),
    "YourMT3+": lambda f: [(t, m, 1.0) for t, m in ymt3_notes(os.path.basename(f)[:-5])],  # no loudness: all strong
}
res = {(l, p): {h: [0, 0, 0] for h in dev} for l in listeners for p in ("DP", "DP x timbre")}
for held in dev:
    torch.manual_seed(0)
    tm = timbre.train([timbre.recording_features(f) for f in paths if player(f) != held and song(f) != "3"])
    for f in [f for f in paths if player(f) == held and song(f) == "3"]:
        truth = load_truth(f)
        for lname, listen in listeners.items():
            na = listen(f)
            notes = [(t, m) for t, m, _ in na]
            amps = [a for *_, a in na]
            pairs = match(truth, notes)
            for pname, pr in (("DP", None), ("DP x timbre", timbre.audio_probs(tm, wav(f), notes) if notes else None)):
                spots = tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY, pr) if notes else []
                r = res[(lname, pname)][held]
                r[0] += sum(spots[j] == truth[i][2] for i, j in pairs.items())
                r[1] += len(notes)
                r[2] += len(truth)
    print(f"held-out {held} done", flush=True)
print(f"\n{'listener':12} {'picker':12} {'end-to-end':>16} {'tab F1':>16}")
for (l, p), v in res.items():
    e = [a / n for a, _, n in v.values()]
    f1s = [tab_f1(a, h, n) for a, h, n in v.values()]
    print(f"{l:12} {p:12} {statistics.mean(e):8.1%} ± {statistics.stdev(e):4.1%} {statistics.mean(f1s):8.1%} ± {statistics.stdev(f1s):4.1%}")
print("GuitarSet progression 3, each player held out (new player AND new songs).")
