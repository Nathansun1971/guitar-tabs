"""Does a hint from the player ("my hand started around fret X") help? Kenneth's 9 sections (tabs/private).
Hint = what a player would type: the lowest fret of the first fretted chord/note in the tab (capo-relative).
  start: hint applies for the first 3 s only (the picker is free after that)
  whole: hint applies to the whole clip
Pipelines as in the web app: Fast = Basic Pitch -> two-pass DP; Best = YourMT3+ -> DP x timbre.
    .venv/bin/python tools/hint_eval.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tab
import timbre
from kenneth_video import SONGS
from score_clip import flatten_ours, flatten_tab, score
from tabparse import capo_of, parse

WEIGHTS = (0, 0.25, 0.5, 1.0)
MODES = {"start": 3.0, "whole": None}


def first_fret(columns):
    for col in columns:
        fretted = [f for _, f in col if f > 0]
        if fretted:
            return min(fretted)
    return 0


def main():
    model = timbre.load_model()
    res = {}
    for vid, (_, _, tab_file, start, end) in SONGS.items():
        text = open("tabs/private/" + tab_file).read()
        capo, cols = capo_of(text), parse(text)
        truth, h = flatten_tab(cols), first_fret(cols)
        clip = tab.get_audio(f"audio/input/{vid}.wav", start, end - start)
        for pipe in ("Fast", "Best"):
            na = tab.transcribe(clip, with_amp=True) if pipe == "Fast" else tab.transcribe_ymt3(clip, with_amp=True)
            real = [(t, m) for t, m, _ in na]
            notes = [(t, m - capo) for t, m in real]
            amps = [a for *_, a in na]
            probs = timbre.audio_probs(model, clip, real) if pipe == "Best" else None
            for mode, secs in MODES.items():
                for w in WEIGHTS:
                    tab.W_HINT = w
                    spots = tab.assign_two_pass(notes, amps, tab.STRONG_VELOCITY, probs, (h, secs) if w else None)
                    r = score(flatten_ours(notes, spots), truth)
                    key = (pipe, mode, w)
                    res.setdefault(key, {})[tab_file] = (r["right_spot"], r["tab_notes"])
        print(f"{tab_file:32} hint fret {h}", flush=True)
    songs = list(res[("Fast", "start", 0)])
    print(f"\n{'':22}" + "".join(f"{s.split('_m')[0][:10]:>11}" for s in songs) + f"{'TOTAL':>9}")
    for (pipe, mode, w), per in res.items():
        if mode == "whole" and w == 0:
            continue
        name = f"{pipe} {'no hint' if w == 0 else f'{mode} W={w}'}"
        tot = sum(a for a, _ in per.values()) / sum(n for _, n in per.values())
        print(f"{name:22}" + "".join(f"{per[s][0] / per[s][1]:>11.0%}" for s in songs) + f"{tot:>9.1%}")


if __name__ == "__main__":
    main()
