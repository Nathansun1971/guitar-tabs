"""Does shape memory (tab.W_RESPOT: a cost when a pitch in two chords in a row changes spot) help? Sweep the weight.
  1. GuitarSet dev (players 00-04): Basic Pitch -> two-pass DP, true timing match (comp and solo separately)
  2. Kenneth Acoustic 9 sections: Best (YourMT3+ -> DP x timbre), order match
  3. Tutorial intro (tabs/private/intro_tutorial.txt): Best
  4. Coldplay Sparks 0-30 s (no tab): how often a pitch changes spot within 2 s ("fingering flips")
    .venv/bin/python tools/shape_check.py
"""
import glob
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
from audio_eval import MIC_DIR, match, raw_output
from eval import TEST_PLAYER, load_truth
from score_clip import flatten_ours, flatten_tab, score
from tabparse import parse, capo_of
from kenneth_video import SONGS

WEIGHTS = (1.0,)  # shape memory sweep done (journal Dec 25); now 1.0 only
res = {}
def add(name, w, right, total):
    r = res.setdefault((name, w), [0, 0]); r[0] += right; r[1] += total

gs = []
for f in sorted(glob.glob("data/guitarset/*.jams")):
    if os.path.basename(f)[:2] == TEST_PLAYER or not load_truth(f):
        continue
    na = tab.notes_from_raw(*raw_output(os.path.join(MIC_DIR, os.path.basename(f)[:-5] + "_mic.wav")), with_amp=True)
    if na:
        gs.append(("comp" if "_comp" in f else "solo", [(t, m) for t, m, _ in na], [a for *_, a in na], load_truth(f)))
ken = []
for vid, (_, _, tab_file, start, end) in SONGS.items():
    text = open("tabs/private/" + tab_file).read()
    ken.append((tab.get_audio(f"audio/input/{vid}.wav", start, end - start), capo_of(text), flatten_tab(parse(text))))
intro = flatten_tab(parse(open("tabs/private/intro_tutorial.txt").read()))

def flips(notes, spots):
    last, n = {}, 0
    for (t, m), sp in zip(notes, spots):
        if m in last and t - last[m][0] <= 2.0 and sp != last[m][1]:
            n += 1
        last[m] = (t, sp)
    return n

sparks = {}
for w in WEIGHTS:
    tab.W_RESPOT = w
    for kind, notes, amps, truth in gs:
        spots = tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY)
        add(f"GuitarSet dev {kind}, Fast DP", w, sum(spots[j] == truth[i][2] for i, j in match(truth, notes).items()), len(truth))
    for clip, capo, truth in ken:
        notes, spots = tab.make_tab(clip, listener="ymt3", timbre=True, capo=capo)
        add("Kenneth 9 songs, Best", w, score(flatten_ours(notes, spots), truth)["right_spot"], len(truth))
    notes, spots = tab.make_tab("audio/uploads/a2aa252f21.wav", listener="ymt3", timbre=True)
    add("Tutorial intro, Best", w, score(flatten_ours(notes, spots), intro)["right_spot"], len(intro))
    notes, spots = tab.make_tab("audio/input/Ar48yzjn1PE_0s_30.0.wav", listener="ymt3", timbre=True)
    sparks[w] = flips(notes, spots)
    print(f"W_RESPOT {w} done", flush=True)

print(f"\n{'test':32} " + " ".join(f"{w:>8}" for w in WEIGHTS) + "   (end-to-end)")
for name in dict.fromkeys(k for k, _ in res):
    print(f"{name:32} " + " ".join(f"{res[(name, w)][0] / res[(name, w)][1]:>8.1%}" for w in WEIGHTS))
print(f"{'Sparks fingering flips (no tab)':32} " + " ".join(f"{sparks[w]:>8}" for w in WEIGHTS))
