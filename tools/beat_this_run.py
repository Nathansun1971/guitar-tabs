"""Run Beat This! (CPJKU, 2024, MIT) on audio files; save beats + downbeats as JSON.
Runs in its own venv (third_party/beat-venv) so its torchaudio can't break the main one.
    third_party/beat-venv/bin/python tools/beat_this_run.py OUT_DIR a.wav b.wav ...
Writes OUT_DIR/<file name without extension>.json = {"beats": [s, ...], "downbeats": [s, ...]}
"""
import json
import os
import sys

from beat_this.inference import File2Beats

out_dir, paths = sys.argv[1], sys.argv[2:]
os.makedirs(out_dir, exist_ok=True)
model = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)  # final0 = the paper's main model
for p in paths:
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(p))[0] + ".json")
    if os.path.exists(out):
        continue
    beats, downbeats = model(p)
    json.dump({"beats": [round(float(b), 4) for b in beats], "downbeats": [round(float(d), 4) for d in downbeats]},
              open(out, "w"))
    print("done", os.path.basename(p), len(beats), "beats", flush=True)
