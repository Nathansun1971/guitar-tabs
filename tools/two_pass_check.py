"""Does the two-pass DP (quiet notes can't steer the hand) still earn its place? Sweep its loudness cutoff.
Cutoff 45 = plain DP (Basic Pitch already drops notes below velocity 45, so every kept note steers).
Basic Pitch only (YourMT3+ gives no loudness, so two-pass never changes it).
  1. GuitarSet, all dev recordings (players 00-04), true-timing match: DP alone
  2. GuitarSet progression 3, each player held out: DP x timbre (timbre trained on the other players' prog 1-2)
  3. Kenneth Acoustic, 9 sections (tabs/private), order match: DP and DP x timbre
    .venv/bin/python tools/two_pass_check.py
"""
import glob
import os
import sys
import torch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
import timbre
from audio_eval import MIC_DIR, match, raw_output
from eval import TEST_PLAYER, load_truth
from score_clip import flatten_ours, flatten_tab, score
from tabparse import parse, capo_of
from kenneth_video import SONGS

CUTOFFS = (45, 50, 55, 60)  # 60 = current tab.STRONG_VELOCITY
dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
player = lambda f: os.path.basename(f)[:2]
wav = lambda f: os.path.join(MIC_DIR, os.path.basename(f)[:-5] + "_mic.wav")


def gs_score(f, cut, probs=None, cache={}):
    if f not in cache:
        na = tab.notes_from_raw(*raw_output(wav(f)), with_amp=True)
        cache[f] = ([(t, m) for t, m, _ in na], [a for *_, a in na], load_truth(f))
    notes, amps, truth = cache[f]
    spots = tab.assign_two_pass(notes, amps, cut, probs) if notes else []
    pairs = match(truth, notes)
    return sum(spots[j] == truth[i][2] for i, j in pairs.items()), len(truth)


res = {}
for cut in CUTOFFS:
    r = [gs_score(f, cut) for f in paths]
    res[("GuitarSet all dev, DP", cut)] = (sum(a for a, _ in r), sum(n for _, n in r))
print("GuitarSet DP done", flush=True)

for held in dev:
    torch.manual_seed(0)
    tm = timbre.train([timbre.recording_features(f) for f in paths if player(f) != held and song(f) != "3"])
    for f in [f for f in paths if player(f) == held and song(f) == "3"]:
        notes = [(t, m) for t, m, _ in tab.notes_from_raw(*raw_output(wav(f)), with_amp=True)]
        pr = timbre.audio_probs(tm, wav(f), notes) if notes else None
        for cut in CUTOFFS:
            a, n = gs_score(f, cut, pr)
            k = ("GuitarSet prog 3, DP x timbre", cut)
            res[k] = (res.get(k, (0, 0))[0] + a, res.get(k, (0, 0))[1] + n)
print("GuitarSet timbre done", flush=True)

model = timbre.load_model()
for vid, (_, _, tab_file, start, end) in SONGS.items():
    text = open("tabs/private/" + tab_file).read()
    capo, truth = capo_of(text), flatten_tab(parse(text))
    clip = tab.get_audio(f"audio/input/{vid}.wav", start, end - start)
    na = tab.transcribe(clip, with_amp=True)
    real = [(t, m) for t, m, _ in na]
    notes = [(t, m - capo) for t, m in real]  # capo-relative, as make_tab does
    amps = [a for *_, a in na]
    pr = timbre.audio_probs(model, clip, real)
    for cut in CUTOFFS:
        for name, probs in (("Kenneth 9 songs, DP", None), ("Kenneth 9 songs, DP x timbre", pr)):
            r = score(flatten_ours(notes, tab.assign_two_pass(notes, amps, cut, probs)), truth)
            k = (name, cut)
            res[k] = (res.get(k, (0, 0))[0] + r["right_spot"], res.get(k, (0, 0))[1] + r["tab_notes"])

print(f"\n{'test':34} " + " ".join(f"{'cut ' + str(c) + (' (plain)' if c == 45 else ' (now)' if c == 60 else ''):>15}" for c in CUTOFFS))
for name in dict.fromkeys(k for k, _ in res):
    print(f"{name:34} " + " ".join(f"{res[(name, c)][0] / res[(name, c)][1]:>15.1%}" for c in CUTOFFS))
print("end-to-end = real notes heard AND on the right string+fret")
