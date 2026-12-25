"""Full-song mode: does separating the guitar (Demucs htdemucs_6s) before Best help on band recordings,
and does it hurt on solo guitar (if not, the app can always separate)?
  1. Fake band mixes (tools/demucs_test.py: GuitarSet player 00 guitar + a real song's accompaniment, equal
     loudness, 10 clips): clean guitar | mix | Demucs(mix), Fast (Basic Pitch + DP) and Best (YourMT3+ + DP x
     timbre). Note F1 and end-to-end (heard AND right string+fret), true timing match.
     Caveat: the saved timbre model saw GuitarSet player 00 in training, so Best's string picks are optimistic on
     these clips. Compare rows with each other, not with other numbers.
  2. Kenneth Acoustic, 9 solo-guitar sections (tabs/private): Best with and without Demucs, order match.
    .venv/bin/python tools/full_song_eval.py
"""
import glob
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
from audio_eval import match, f1
from eval import load_truth
from score_clip import flatten_ours, flatten_tab, score
from tabparse import parse, capo_of
from kenneth_video import SONGS

MODES = {"Fast": dict(listener="basic-pitch"), "Best": dict(listener="ymt3", timbre=True)}
res = {}
for jams in sorted(glob.glob("data/guitarset/00_*3-*.jams"))[:10]:
    name = os.path.basename(jams)[:-5]
    truth = load_truth(jams)
    for inp, wav, sep in (("clean guitar", f"data/guitarset/mic/{name}_mic.wav", False),
                          ("guitar + band", f"data/mixtest/{name}_mix.wav", False),
                          ("Demucs(guitar + band)", f"data/mixtest/{name}_mix.wav", True)):
        for mode, kw in MODES.items():
            notes, spots = tab.make_tab(wav, separate=sep, **kw)
            pairs = match(truth, notes)
            r = res.setdefault((inp, mode), [0, 0, 0, 0])
            r[0] += len(pairs); r[1] += len(notes); r[2] += len(truth)
            r[3] += sum(spots[j] == truth[i][2] for i, j in pairs.items())
    print("done", name, flush=True)

print(f"\n{'fake band mixes (10 clips)':34} {'precision':>9} {'recall':>7} {'F1':>6} {'end-to-end':>11}")
for (inp, mode), (right, heard, real, spot) in res.items():
    p, r, f = f1(right, heard, real)
    print(f"{inp + ', ' + mode:34} {p:>9.1%} {r:>7.1%} {f:>6.1%} {spot / real:>11.1%}")

ken = {False: [0, 0], True: [0, 0]}
for vid, (_, _, tab_file, start, end) in SONGS.items():
    text = open("tabs/private/" + tab_file).read()
    truth = flatten_tab(parse(text))
    clip = tab.get_audio(f"audio/input/{vid}.wav", start, end - start)
    for sep in (False, True):
        notes, spots = tab.make_tab(clip, separate=sep, capo=capo_of(text), **MODES["Best"])
        r = score(flatten_ours(notes, spots), truth)
        ken[sep][0] += r["right_spot"]; ken[sep][1] += r["tab_notes"]
print(f"\nKenneth 9 solo songs, Best: no Demucs {ken[False][0] / ken[False][1]:.1%} | with Demucs {ken[True][0] / ken[True][1]:.1%}")
