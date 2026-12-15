"""Real video test (Phase 2.75) on Kenneth Acoustic sections: does the camera's hand position help the DP?

1. Hand tracks come from tools/hand_track.py (MediaPipe, other venv) -> video/tracks/<id>.csv
2. Neck map per video (static camera): x of the nut and of the 12th fret wire, measured once from a frame. Fret
   spacing does the rest: fret n sits at L*(1 - 2^(-n/12)) from the nut, L = 2 * (nut to 12th fret).
3. Hand position = fret under the fretting hand's index fingertip (fretting hand = the one nearer the headstock).
4. Check vs the tab: each fretted tab note gets a time from the notes we heard (order alignment, score_clip).
5. Use it: DP cost W_VIDEO * |shape's lowest fret - video hint| (same as tools/video_oracle.py), end-to-end.

    .venv/bin/python tools/kenneth_video.py
"""
import csv
import math
import os
import statistics
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
from score_clip import align, flatten_tab
from tabparse import parse, capo_of

W = 1920  # video width in pixels (tracks are stored as 0-1)
WINDOW = 2.0  # seconds: the hint is the average hand position over this window (as in the oracle)
# id: (nut x, 12th-fret x, tab file, section start, end), measured on a 1920x1080 frame
# (nut and 12th fret read off the fret-dot inlays; every inlay checked to fall within ~0.1 fret of the rule)
SONGS = {
    "Hricc5TNDs4": (1672.5, 927.5, "here_comes_the_sun_m2-5.txt", 5.7, 13.4),
    "Z-AMD1YzWe0": (1514, 814, "24k_magic_m1-5.txt", 1.2, 11.9),
    "vj1ECbSxG6Q": (1607, 896, "luther_m2-3.txt", 5.5, 13.2),
    "O0UvUHcmSNM": (1567, 942, "blinding_lights_m6-9.txt", 16.2, 29.8),
    "7lZ6HOnFxb0": (1520, 725, "bad_romance_m1-5.txt", 4.5, 14.0),
    "UCZw6L62wlk": (1607, 870, "no1_party_anthem_m2-3.txt", 5.6, 9.9),
    "Gpv0TbNNvdk": (1645, 835, "risk_it_all_m2-4.txt", 5.8, 16.2),
    "O4yxidgWnJ8": (1580, 859, "feel_good_inc_m1-6.txt", 4.3, 14.6),
    "bqsr-AmG81o": (1610, 896, "with_or_without_you_m2-3.txt", 5.8, 10.4),
}


def fret_at(x, nut, f12):
    """Pixel x along the neck -> fret position (real frets, not capo-relative). 0 = at the nut."""
    L = 2 * (nut - f12)
    d = min(max(nut - x, 0), 0.97 * L)
    return -12 * math.log2(1 - d / L)


assert abs(fret_at(927.5, 1672.5, 927.5) - 12) < 1e-9 and fret_at(1672.5, 1672.5, 927.5) == 0


def hand_track(vid, nut, f12):
    """-> sorted [(time, fret under the index fingertip)] for frames where the fretting hand was found.
    A pressing finger sits just behind its fret wire, so fret position 4.3 = 5th fret."""
    frames = {}
    L = 2 * (nut - f12)
    body_side = nut - L * (1 - 2 ** (-17 / 12))  # x of fret 17: left of this is the soundhole = picking hand
    with open(f"video/tracks/{vid}.csv") as f:
        for r in csv.DictReader(f):
            t, x = float(r["time"]), float(r["index_x"]) * W
            if x < body_side:
                continue  # the picking hand (only hand found in this frame): no fretting info
            if t not in frames or x > frames[t]:  # fretting hand = index tip nearest the headstock (right)
                frames[t] = x
    return sorted((t, math.floor(fret_at(x, nut, f12)) + 1) for t, x in frames.items())


def window_mean(track, t, half=WINDOW / 2):
    near = [f for u, f in track if abs(u - t) <= half]
    return sum(near) / len(near) if near else None


def main():
    w_videos = (0, 0.2, 0.5, 1)
    modes = ("basic-pitch", "bp+timbre", "best")
    totals = {(mode, w): [0, 0] for mode in modes for w in w_videos}
    for vid, (nut, f12, tab_file, start, end) in SONGS.items():
        text = open("tabs/private/" + tab_file).read()
        capo = capo_of(text)
        truth = flatten_tab(parse(text))
        track = [(t - start, f - capo) for t, f in hand_track(vid, nut, f12) if start - 1 <= t <= end + 1]  # capo-relative
        for mode in modes:
            kw = {"basic-pitch": {}, "bp+timbre": dict(timbre=True), "best": dict(listener="ymt3", timbre=True)}[mode]
            notes, spots = tab.make_tab(f"audio/input/{vid}.wav", start, end - start, capo=capo, **kw)
            order = [i for g in tab.group_notes(notes) for i in sorted(g, key=lambda i: notes[i][1]) if spots[i]]
            pairs = align([m for m, _ in truth], [notes[i][1] for i in order])
            if mode == "best":  # 1) how close is the camera to the tab? (fretted notes we could time)
                errs = []
                for i, j in pairs:
                    s, fret = truth[i][1]
                    if fret > 0:
                        v = window_mean(track, notes[order[j]][0], 0.25)
                        if v is not None:
                            errs.append(v - fret)
                assert errs, f"{tab_file}: no fretted tab note could be timed (wrong tab or section times?)"
                within = sum(abs(e) <= 2 for e in errs) / len(errs)
                print(f"{tab_file}: camera vs tab on {len(errs)} fretted notes: mean error {statistics.mean(errs):+.1f} "
                      f"frets (+ = camera says higher), typical miss {statistics.mean(map(abs, errs)):.1f}, "
                      f"within 2 frets {within:.0%}")
            # 2) re-pick strings with the video hint as an extra DP cost (two_pass off: plain assign, same as oracle)
            probs = None
            if mode != "basic-pitch":
                import timbre
                probs = timbre.audio_probs(timbre.load_model(), tab.get_audio(f"audio/input/{vid}.wav", start, end - start),
                                           [(t, m + capo) for t, m in notes])
            steps = tab.group_notes(notes)
            for w in w_videos:
                hint = [window_mean(track, notes[g[0]][0]) for g in steps]

                def cost(k, shape):
                    c = 0.0
                    if probs is not None:
                        c += tab.W_NN * sum(-math.log(probs[i][s] + 1e-6) for i, (s, _) in zip(steps[k], shape))
                    fretted = [f for _, f in shape if f > 0]
                    if w and hint[k] is not None and fretted:
                        c += w * abs(min(fretted) - hint[k])
                    return c
                path = tab.best_path([tab.shapes([notes[i][1] for i in g]) for g in steps], cost)
                spot = {i: s for g, shape in zip(steps, path) for i, s in zip(g, shape)}
                right = sum(spot.get(order[j]) == truth[i][1] for i, j in pairs)
                totals[(mode, w)][0] += right
                totals[(mode, w)][1] += len(truth)
                print(f"  {mode:11} W_VIDEO={w}: end-to-end {right / len(truth):.1%}")
    print("\nall sections:")
    for (mode, w), (r, n) in totals.items():
        print(f"  {mode:11} W_VIDEO={w}: {r}/{n} = {r / n:.1%}")


if __name__ == "__main__":
    main()
