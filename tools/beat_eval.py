"""How well do we find the beat? GuitarSet dev (players 00-04; 05 untouched), mic audio.
Truth = the JAMS beat_position labels (players recorded to a click, so these are exact).
Score = F-measure with a 70 ms window (the standard in beat-tracking papers): a predicted beat is a hit if it lands
within 70 ms of a real beat, each real beat matched at most once.
  Beat This!  (cached by: third_party/beat-venv/bin/python tools/beat_this_run.py data/guitarset/beats <wavs>)
  librosa     (librosa.beat.beat_track, the classic baseline; no downbeats)
    .venv/bin/python tools/beat_eval.py
"""
import glob
import json
import os
import statistics
import sys

import librosa
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eval import TEST_PLAYER

WINDOW = 0.07


def truth(jams_path):
    """(beats, downbeats, tempo) from a GuitarSet JAMS file."""
    j = json.load(open(jams_path))
    pos = next(a for a in j["annotations"] if a["namespace"] == "beat_position")["data"]
    tempo = next(a for a in j["annotations"] if a["namespace"] == "tempo")["data"][0]["value"]
    return [d["time"] for d in pos], [d["time"] for d in pos if d["value"]["position"] == 1], tempo


def f_measure(pred, real, window=WINDOW):
    """Greedy one-to-one matching in time order; both lists sorted."""
    if not pred or not real:
        return 0.0
    used, hits = set(), 0
    for p in pred:
        best = min((abs(p - r), k) for k, r in enumerate(real) if k not in used) if len(used) < len(real) else None
        if best and best[0] <= window:
            used.add(best[1])
            hits += 1
    precision, recall = hits / len(pred), hits / len(real)
    return 0 if hits == 0 else 2 * precision * recall / (precision + recall)


assert f_measure([0.0, 0.5, 1.03], [0.0, 0.5, 1.0]) == 1.0
assert abs(f_measure([0.0, 0.5], [0.0, 0.5, 1.0, 1.5]) - 2 / 3) < 1e-9


def tempo_of(beats):
    return 60 / float(np.median(np.diff(beats))) if len(beats) > 1 else 0


def main():
    jams = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] != TEST_PLAYER]
    rows = []
    for f in jams:
        name = os.path.basename(f)[:-5]
        cache = f"data/guitarset/beats/{name}_mic.json"
        if not os.path.exists(cache):
            continue
        beats, downs, tempo = truth(f)
        bt = json.load(open(cache))
        y, sr = librosa.load(f"data/guitarset/mic/{name}_mic.wav", sr=22050)
        _, lb = librosa.beat.beat_track(y=y, sr=sr, units="time")
        lb = list(lb)
        ok = lambda t: abs(t - tempo) / tempo <= 0.04
        rows.append({
            "style": name.split("_")[-1],
            "bt_beat": f_measure(bt["beats"], beats), "bt_down": f_measure(bt["downbeats"], downs),
            "lr_beat": f_measure(lb, beats),
            "bt_tempo": ok(tempo_of(bt["beats"])), "lr_tempo": ok(tempo_of(lb)),
            "lr_tempo_x2": any(ok(tempo_of(lb) * k) for k in (0.5, 1, 2)),
        })
    print(f"{len(rows)} recordings (GuitarSet dev, mic)\n")
    print(f"{'':10} {'beat F':>8} {'downbeat F':>11} {'tempo ±4%':>10}")
    for style in ("comp", "solo", None):
        r = [x for x in rows if style is None or x["style"] == style]
        m = lambda k: statistics.mean(x[k] for x in r)
        label = style or "all"
        print(f"Beat This! {label:5} {m('bt_beat'):7.1%} {m('bt_down'):10.1%} {m('bt_tempo'):9.1%}")
        print(f"librosa    {label:5} {m('lr_beat'):7.1%} {'-':>10} {m('lr_tempo'):9.1%}  (x2/÷2 allowed: {m('lr_tempo_x2'):.1%})")


if __name__ == "__main__":
    main()
