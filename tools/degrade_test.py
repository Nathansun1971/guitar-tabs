"""Proxy for YouTube audio: does timbre survive phone-ish recording + compression, and does training on degraded
copies help? GuitarSet mic audio -> ffmpeg (band-limit like a phone mic, room echo, compressor, 64 kbps AAC).
Test: progression 3, each player held out (timbre trains on the other players' progressions 1-2).
  .venv/bin/python tools/degrade_test.py
"""
import glob
import os
import statistics
import subprocess
import sys
import torch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
import timbre
from eval import load_truth

FFMPEG = "/opt/homebrew/bin/ffmpeg"
CHAIN = "highpass=f=150,lowpass=f=7000,aecho=0.8:0.5:35|60:0.25|0.15,acompressor=threshold=0.1:ratio=4"
OUT = "data/guitarset/degraded"
os.makedirs(OUT, exist_ok=True)
paths = [f for f in sorted(glob.glob("data/guitarset/0[0-4]_*.jams")) if load_truth(f)]
song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
player = lambda f: os.path.basename(f)[:2]


def degraded(f):
    name = os.path.basename(f)[:-5]
    wav = f"{OUT}/{name}.wav"
    if not os.path.exists(wav):
        m4a = f"{OUT}/{name}.m4a"
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", f"data/guitarset/mic/{name}_mic.wav", "-af", CHAIN,
                        "-c:a", "aac", "-b:a", "64k", m4a], check=True)
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", m4a, "-ac", "1", "-ar", "44100", wav], check=True)
        os.remove(m4a)
    return wav


cache = {}


def deg_features(f):
    if f not in cache:
        cache[f] = timbre.file_features(degraded(f), load_truth(f))
    return cache[f]


res = {k: {} for k in ("DP", "timbre trained clean", "timbre trained clean + degraded")}
for held in sorted({player(f) for f in paths}):
    tr = [f for f in paths if player(f) != held and song(f) != "3"]
    te = [f for f in paths if player(f) == held and song(f) == "3"]
    torch.manual_seed(0)
    clean = timbre.train([timbre.recording_features(f) for f in tr])
    torch.manual_seed(0)
    both = timbre.train([timbre.recording_features(f) for f in tr] + [deg_features(f) for f in tr])
    for f in te:
        truth = load_truth(f)
        notes = [(t, m) for t, m, _ in truth]
        x, mask, _ = deg_features(f)
        for k, tm in (("DP", None), ("timbre trained clean", clean), ("timbre trained clean + degraded", both)):
            pr = timbre.probs(tm, x, mask).tolist() if tm else None
            spots = [s for g in tab.assign(notes, pr) for _, s in g]
            r = res[k].setdefault(held, [0, 0])
            r[0] += sum(s == h for s, (_, _, h) in zip(spots, truth))
            r[1] += len(truth)
    print(f"held-out {held}: " + "   ".join(f"{k} {v[held][0] / v[held][1]:.1%}" for k, v in res.items()), flush=True)
for k, v in res.items():
    accs = [a / n for a, n in v.values()]
    print(f"degraded audio, {k:32} {statistics.mean(accs):.1%} ± {statistics.stdev(accs):.1%}")
