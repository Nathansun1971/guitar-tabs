"""Do the listeners survive YouTube-like audio? Basic Pitch vs YourMT3+ on clean vs degraded copies of
GuitarSet player 00, progression 3 (YourMT3+ never trained on progression 3; Basic Pitch trained on all of it).
  .venv/bin/python tools/degrade_listeners.py   (after tools/degrade_test.py and YourMT3+ on the degraded files)
"""
import csv
import glob
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
from audio_eval import MIC_DIR, f1, match, raw_output, ymt3_notes
from eval import load_truth


def ymt3_csv(path):
    with open(path) as f:
        return sorted((float(t), int(m)) for t, m, p in csv.reader(f) if tab.positions(int(m)) and 24 <= int(p) <= 31)


paths = sorted(f for f in glob.glob("data/guitarset/00_*3-*.jams") if load_truth(f))
rows = {}
for f in paths:
    name = os.path.basename(f)[:-5]
    deg_csv = f"data/guitarset/ymt3_degraded/{name}.csv"
    if not os.path.exists(deg_csv):
        continue
    truth = load_truth(f)
    for label, notes in (
            ("Basic Pitch, clean", tab.notes_from_raw(*raw_output(os.path.join(MIC_DIR, name + "_mic.wav")))),
            ("Basic Pitch, degraded", tab.notes_from_raw(*raw_output(f"data/guitarset/degraded/{name}.wav",
                                                                     "data/guitarset/bp_raw_degraded"))),
            ("YourMT3+, clean", ymt3_notes(name)),
            ("YourMT3+, degraded", ymt3_csv(deg_csv))):
        r = rows.setdefault(label, [0, 0, 0])
        r[0] += len(match(truth, notes))
        r[1] += len(notes)
        r[2] += len(truth)
for label, (hit, heard, real) in rows.items():
    p, r, f = f1(hit, heard, real)
    print(f"{label:22} precision {p:.1%}  recall {r:.1%}  F1 {f:.1%}   ({real} real notes)")

# Full pipeline on the degraded audio: YourMT3+ -> DP (x timbre). Timbre trains on the OTHER players' progressions
# 1-2 (clean, or clean + degraded copies), so player 00's progression 3 is new player AND new songs.
import torch
import timbre
others = [f for f in sorted(glob.glob("data/guitarset/0[1-4]_*.jams")) if load_truth(f) and
          os.path.basename(f).split("_")[1].split("-")[0][-1] != "3"]
torch.manual_seed(0)
clean_tm = timbre.train([timbre.recording_features(f) for f in others])
torch.manual_seed(0)
deg_tm = timbre.train([timbre.recording_features(f) for f in others] + timbre.degraded_features(others))
ok = {"DP": 0, "DP x timbre (trained clean)": 0, "DP x timbre (clean + degraded)": 0}
n_real = 0
for f in paths:
    name = os.path.basename(f)[:-5]
    truth = load_truth(f)
    wav = f"data/guitarset/degraded/{name}.wav"
    notes = ymt3_csv(f"data/guitarset/ymt3_degraded/{name}.csv")
    pairs = match(truth, notes)
    n_real += len(truth)
    for k, tm in (("DP", None), ("DP x timbre (trained clean)", clean_tm), ("DP x timbre (clean + degraded)", deg_tm)):
        pr = timbre.audio_probs(tm, wav, notes) if tm else None
        spots = tab.assign_two_pass(notes, [1.0] * len(notes), tab.STRONG_VELOCITY, pr)
        ok[k] += sum(spots[j] == truth[i][2] for i, j in pairs.items())
for k, v in ok.items():
    print(f"degraded audio, YourMT3+ -> {k:32} end-to-end {v / n_real:.1%}")
