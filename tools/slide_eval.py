"""Slides vs hammer-ons/pull-offs: labels from GuitarSet's per-string pitch curves, and a check of our detector.

GuitarSet recorded each string on its own pickup, so for two back-to-back notes on one string we can SEE how the
pitch got from A to B: a slide glides through the frets in between (many frames at in-between pitches), a
hammer-on/pull-off jumps (a frame or two). Dev players only (player 05 is the final test set).

Usage: python tools/slide_eval.py
"""
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from eval import TEST_PLAYER

LINK_GAP = 0.08   # s: B starts within this of A ending = the string never stopped (legato)
MAX_STEP = 7      # semitones: bigger moves are shifts, not slides
GLIDE_FRAMES = 3  # in-between frames (~6 ms each) that make it a slide


def midi(hz):
    return 69 + 12 * math.log2(hz / 440)


def glides(pts, a, b, tb):
    """Does the pitch curve slide from a to b around time tb? Needs a run of consecutive frames (no gap) at
    in-between pitches that keeps moving toward b and covers at least half the distance. A picked or hammered
    note jumps (0-2 frames), and the pitch wobble when a string is plucked doesn't move steadily."""
    lo, hi = sorted((a, b))
    run, best = [], []
    for t, m in pts:
        if not tb - 0.2 <= t <= tb + 0.15:
            continue
        inside = lo + 0.25 < m < hi - 0.25
        steady = run and t - run[-1][0] < 0.012 and (m - run[-1][1]) * (b - a) >= -0.05
        if inside and (steady or not run):
            run.append((t, m))
        else:
            run = [(t, m)] if inside else []
        if len(run) > len(best):
            best = list(run)
    return len(best) >= GLIDE_FRAMES and abs(best[-1][1] - best[0][1]) >= 0.5 * (hi - lo - 0.5)


def labeled_pairs(jams_path):
    """-> [(string, a_start, a_midi, b_start, b_midi, "slide" or "legato")] for legato pairs on one string."""
    j = json.load(open(jams_path))
    notes = [a for a in j["annotations"] if a["namespace"] == "note_midi"]
    curves = [a for a in j["annotations"] if a["namespace"] == "pitch_contour"]
    out = []
    for s in range(6):
        ns = sorted(notes[s]["data"], key=lambda n: n["time"])
        c = curves[s]["data"]
        pts = [(t, midi(v["frequency"])) for t, v in zip(c["time"], c["value"]) if v["voiced"] and v["frequency"] > 0]
        for a, b in zip(ns, ns[1:]):
            step = round(b["value"]) - round(a["value"])
            if not 1 <= abs(step) <= MAX_STEP or b["time"] - (a["time"] + a["duration"]) > LINK_GAP:
                continue
            out.append((s, a["time"], round(a["value"]), b["time"], round(b["value"]),
                        "slide" if glides(pts, a["value"], b["value"], b["time"]) else "legato"))
    return out


SR, HOP, BPS = 22050, 256, 3  # CQT: 3 bins per semitone, ~12 ms frames


def pitch_map(wav):
    """Audio -> (dB CQT with 3 bins/semitone from E2, frame times)."""
    import librosa
    import numpy as np
    y, _ = librosa.load(wav, sr=SR)
    C = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.midi_to_hz(39.5), n_bins=BPS * 52,
                           bins_per_octave=12 * BPS))
    return librosa.amplitude_to_db(C, ref=np.max), librosa.frames_to_time(np.arange(C.shape[1]), sr=SR, hop_length=HOP)


def glide_score(cqt, times, ta, a, b, tb):
    """How much louder the in-between pitches get just before note b than they were while a rang (dB).
    A slide passes through them; a hammer-on or a pick goes straight to b."""
    import numpy as np
    lo, hi = sorted((a, b))
    rows = [k for k in range(cqt.shape[0]) if lo + 0.3 < 39.5 + (k + 0.5) / BPS < hi - 0.3]
    if not rows:
        return 0.0
    win = (times >= tb - 0.12) & (times <= tb + 0.03)
    ref = (times >= max(ta + 0.04, tb - 0.35)) & (times < tb - 0.12)
    if not win.any() or not ref.any():
        return 0.0
    band = cqt[rows].mean(axis=0)
    return float(band[win].max() - np.median(band[ref]))


if __name__ == "__main__":
    files = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] != TEST_PLAYER]
    pairs = {f: labeled_pairs(f) for f in files}
    allp = [p for ps in pairs.values() for p in ps]
    print(f"{len(files)} dev files, {len(allp)} legato pairs on one string: "
          f"{sum(p[-1] == 'slide' for p in allp)} slides, {sum(p[-1] == 'legato' for p in allp)} hammer/pull")
    steps = {}
    for p in allp:
        steps.setdefault(abs(p[4] - p[2]), [0, 0])[p[-1] == "slide"] += 1
    print("by step (semitones): [hammer/pull, slide]", dict(sorted(steps.items())))

    # detector: score every labeled pair from the MIC recording; pick the threshold on players 00-03, test on 04
    mic = os.path.join("data", "guitarset", "mic")
    scored = []
    for f, ps in pairs.items():
        wav = os.path.join(mic, os.path.basename(f)[:-5] + "_mic.wav")
        if not ps or not os.path.exists(wav):
            continue
        cqt, times = pitch_map(wav)
        scored += [(os.path.basename(f)[:2], glide_score(cqt, times, p[1], p[2], p[4], p[3]), p[-1] == "slide") for p in ps]

    def prf(rows, th):
        tp = sum(1 for _, x, y in rows if x >= th and y); fp = sum(1 for _, x, y in rows if x >= th and not y)
        fn = sum(1 for _, x, y in rows if x < th and y)
        p, r = tp / max(1, tp + fp), tp / max(1, tp + fn)
        return p, r, 2 * p * r / max(1e-9, p + r)
    train, test = [r for r in scored if r[0] != "04"], [r for r in scored if r[0] == "04"]
    th = max((x for _, x, _ in train), key=lambda t: prf(train, t)[2])
    print(f"threshold {th:.1f} dB (picked on players 00-03)")
    for name, rows in (("train 00-03", train), ("test 04", test)):
        p, r, f1 = prf(rows, th)
        print(f"{name}: {len(rows)} pairs, slides {sum(y for *_, y in rows)}: precision {p:.1%} recall {r:.1%} F1 {f1:.1%}"
              f" | always-slide F1 {prf(rows, -1e9)[2]:.1%}")
