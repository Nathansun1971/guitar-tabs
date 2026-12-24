"""How much should the DP prefer low frets? Sweep W_HEIGHT (cost per fret up the neck) on every test set.
Why: on a tutorial intro (C major, open position) Fast mode put everything at frets 7-10 (32% vs the real tab):
the clip starts mid-chord, the quiet first notes can't anchor the hand (two-pass), and at W_HEIGHT 0.001 a whole
song at fret 8 costs about the same as at fret 0. But 0.04 once made GuitarSet picks too low. Find the balance.
  1. GuitarSet, all dev recordings (players 00-04), Basic Pitch -> two-pass DP, true-timing match
  2. Kenneth Acoustic, 9 sections (tabs/private): Basic Pitch -> DP, and DP x timbre, order match
  3. Tutorial intro (tabs/private/intro_tutorial.txt, audio/uploads/a2aa252f21.wav): Fast and Best
    .venv/bin/python tools/height_check.py
"""
import glob
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
import timbre
from audio_eval import MIC_DIR, match, raw_output
from eval import TEST_PLAYER, load_truth
from score_clip import flatten_ours, flatten_tab, score
from tabparse import parse, capo_of
from kenneth_video import SONGS

HEIGHTS = (0.001, 0.005, 0.01, 0.02, 0.04)  # 0.001 = now
dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
wav = lambda f: os.path.join(MIC_DIR, os.path.basename(f)[:-5] + "_mic.wav")
res = {}


def add(name, w, right, total):
    a, n = res.get((name, w), (0, 0))
    res[(name, w)] = (a + right, n + total)


gs = []
for f in paths:
    na = tab.notes_from_raw(*raw_output(wav(f)), with_amp=True)
    if na:
        gs.append(([(t, m) for t, m, _ in na], [a for *_, a in na], load_truth(f)))
print("GuitarSet loaded", flush=True)

ken, model = [], timbre.load_model()
for vid, (_, _, tab_file, start, end) in SONGS.items():
    text = open("tabs/private/" + tab_file).read()
    capo, truth = capo_of(text), flatten_tab(parse(text))
    clip = tab.get_audio(f"audio/input/{vid}.wav", start, end - start)
    na = tab.transcribe(clip, with_amp=True)
    real = [(t, m) for t, m, _ in na]
    ken.append(([(t, m - capo) for t, m in real], [a for *_, a in na], timbre.audio_probs(model, clip, real), truth))

intro_truth = flatten_tab(parse(open("tabs/private/intro_tutorial.txt").read()))
intro = {"Fast": tab.transcribe("audio/uploads/a2aa252f21.wav", with_amp=True),
         "Best": tab.transcribe_ymt3("audio/uploads/a2aa252f21.wav", with_amp=True)}

for w in HEIGHTS:
    tab.W_HEIGHT = w
    for notes, amps, truth in gs:
        spots = tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY)
        add("GuitarSet dev, DP", w, sum(spots[j] == truth[i][2] for i, j in match(truth, notes).items()), len(truth))
    for notes, amps, pr, truth in ken:
        for name, probs in (("Kenneth 9 songs, DP", None), ("Kenneth 9 songs, DP x timbre", pr)):
            r = score(flatten_ours(notes, tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY, probs)), truth)
            add(name, w, r["right_spot"], r["tab_notes"])
    for q, na in intro.items():
        notes, amps = [(t, m) for t, m, _ in na], [a for *_, a in na]
        r = score(flatten_ours(notes, tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY)), intro_truth)
        add(f"Tutorial intro, {q}", w, r["right_spot"], r["tab_notes"])
    print(f"W_HEIGHT {w} done", flush=True)

print(f"\n{'test':30} " + " ".join(f"{str(w) + (' (now)' if w == 0.001 else ''):>13}" for w in HEIGHTS))
for name in dict.fromkeys(k for k, _ in res):
    print(f"{name:30} " + " ".join(f"{res[(name, w)][0] / res[(name, w)][1]:>13.1%}" for w in HEIGHTS))
print("end-to-end = real notes heard AND on the right string+fret")
