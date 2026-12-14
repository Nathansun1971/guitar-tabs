"""Is Demucs worth it? Make fake band recordings with KNOWN guitar notes and measure.

GuitarSet guitar (mic) + non-guitar accompaniment (Demucs 'no_guitar' stem of a real song) mixed at equal loudness.
Basic Pitch on: clean guitar | the mix | Demucs(mix). Scored against GuitarSet's labels.
  .venv/bin/python tools/demucs_test.py
"""
import glob
import os
import subprocess
import sys
import numpy as np
import soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
from audio_eval import match, f1
from eval import load_truth

ACC = "audio/output/demucs/htdemucs_6s/scom_200s_120/no_guitar.wav"
OUT = "data/mixtest"
os.makedirs(OUT, exist_ok=True)
acc, sr_acc = sf.read(ACC, dtype="float32", always_2d=True)
acc = acc.mean(1)
paths = sorted(glob.glob("data/guitarset/00_*3-*.jams"))[:10]
rows = {"clean guitar": [0, 0, 0], "guitar + band": [0, 0, 0], "Demucs(guitar + band)": [0, 0, 0]}
for k, jams in enumerate(paths):
    name = os.path.basename(jams)[:-5]
    g, sr = sf.read(f"data/guitarset/mic/{name}_mic.wav", dtype="float32", always_2d=True)
    g = g.mean(1)
    assert sr == sr_acc
    start = (k * 10 * sr) % max(1, len(acc) - len(g))
    a = acc[start:start + len(g)]
    a = np.pad(a, (0, len(g) - len(a)))
    a *= np.sqrt((g ** 2).mean() / max(1e-12, (a ** 2).mean()))  # band as loud as the guitar
    mix = f"{OUT}/{name}_mix.wav"
    sf.write(mix, (g + a) / 2, sr)
    sep = f"{OUT}/htdemucs_6s/{name}_mix/guitar.wav"
    if not os.path.exists(sep):
        subprocess.run(["third_party/demucs-venv/bin/python", "-m", "demucs", "-n", "htdemucs_6s", "--two-stems",
                        "guitar", "-o", OUT, mix], check=True, capture_output=True)
    truth = load_truth(jams)
    for label, wav in (("clean guitar", f"data/guitarset/mic/{name}_mic.wav"), ("guitar + band", mix),
                       ("Demucs(guitar + band)", sep)):
        notes = tab.transcribe(wav)
        rows[label][0] += len(match(truth, notes))
        rows[label][1] += len(notes)
        rows[label][2] += len(truth)
    print(f"done {name}", flush=True)
for label, (right, heard, real) in rows.items():
    p, r, f = f1(right, heard, real)
    print(f"{label:22} precision {p:.1%}  recall {r:.1%}  F1 {f:.1%}")
