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
