"""Rhythm: snap note times (seconds) onto a beat grid -> positions in beats (quantization).

Each beat is split into k equal slots: 1 = quarter notes, 2 = eighths, 3 = triplets, 4 = sixteenths.
A DP (Viterbi over beats, like the string picker over notes) picks k for every beat:
  cost = sum over notes in the beat of (distance to its slot / JITTER)^2   timing: stay close to what was played
       + COMPLEXITY[k]                                                    simplicity: don't invent 16ths
       + W_SWITCH if k differs from the last beat that had notes          feel: songs stay straight or swung
       + COLLIDE per pair of separate notes squeezed into one slot        don't merge two real notes
Weights tuned on synthetic rhythms with human-sized timing noise (tools/rhythm_eval.py).
"""
from fractions import Fraction
from fractions import Fraction as F

import numpy as np

SUBDIVISIONS = (1, 2, 3, 4)
JITTER = 0.025            # s, typical human timing error (GuitarSet: median 23 ms off the nearest 16th slot)
COMPLEXITY = {1: 0.0, 2: 0.5, 3: 0.25, 4: 1.5}  # tuned on synthetic songs (tools/rhythm_eval.py): 95.6% right slot
W_SWITCH = 5.0  # top of the search grid; fake songs can't say how often real songs switch feel, may be too strong
COLLIDE = 25.0


def extend_beats(beats, t_first, t_last):
    """Add beats (median spacing) so every note falls inside the beat grid."""
    b = list(beats)
    assert len(b) >= 2, "need at least 2 beats"
    step = float(np.median(np.diff(b)))
    while b[0] > t_first - 1e-9:
        b.insert(0, b[0] - step)
    while b[-1] <= t_last:
        b.append(b[-1] + step)
    return b


def quantize(onsets, beats):
    """onsets: sorted seconds (one per chord/note group). beats: seconds.
    Returns (positions, beats_used, splits): positions = Fraction beats since beats_used[0], per onset;
    splits = chosen k per beat (None for beats without notes)."""
    if not onsets:
        return [], list(beats), []
    b = extend_beats(beats, onsets[0], onsets[-1] + 0.2 * float(np.median(np.diff(beats))))
    # beat each onset belongs to; a note just before a beat (< 1/8 beat early) belongs to that beat's slot 0, so the
    # collision cost sees it next to the note really on the beat
    early = 0.125 * float(np.median(np.diff(b)))
    idx = np.searchsorted(b, np.array(onsets) + early, side="right") - 1
    per_beat = [[] for _ in range(len(b) - 1)]
    for n, (t, i) in enumerate(zip(onsets, idx)):
        per_beat[i].append(n)

    def beat_cost(i, k):
        """(cost, [slot per note]) for splitting beat i into k slots. slot k = the next beat's downbeat."""
        L = b[i + 1] - b[i]
        slots, cost = [], 0.0
        for n in per_beat[i]:
            u = (onsets[n] - b[i]) / L
            j = int(round(u * k))
            cost += ((u - j / k) * L / JITTER) ** 2
            slots.append(j)
        cost += COLLIDE * (len(slots) - len(set(slots)))
        if per_beat[i]:
            cost += COMPLEXITY[k]
        return cost, slots

    # Viterbi over beats. State = k of the last beat that HAD notes (empty beats don't change the feel).
    best = {k: (0.0, []) for k in SUBDIVISIONS}
    for i in range(len(b) - 1):
        if not per_beat[i]:
            best = {k: (c, path + [None]) for k, (c, path) in best.items()}
            continue
        new = {}
        for k in SUBDIVISIONS:
            c_here, _ = beat_cost(i, k)
            prev = min(best, key=lambda p: best[p][0] + (W_SWITCH if p != k else 0))
            c_prev, path = best[prev]
            new[k] = (c_prev + (W_SWITCH if prev != k else 0) + c_here, path + [k])
        best = new
    _, splits = min(best.values(), key=lambda v: v[0])

    positions = [None] * len(onsets)
    for i, k in enumerate(splits):
        if k is None:
            continue
        _, slots = beat_cost(i, k)
        for n, j in zip(per_beat[i], slots):
            positions[n] = Fraction(i) + Fraction(j, k)
    # shortcut: two detections ~50 ms apart (a rolled strum, or a junk duplicate) can't both fit any grid; push the
    # later one a 16th later rather than stack two notes on one spot.
    for n in range(1, len(positions)):
        if positions[n] <= positions[n - 1]:
            positions[n] = positions[n - 1] + Fraction(1, 4)
    return positions, b, splits  # splits: k per beat, None = no notes in that beat


# tiny check: 120 BPM, a quarter, two eighths, a triplet, played slightly late/early
_b = [0, 0.5, 1.0, 1.5, 2.0]
_p, _, _k = quantize([0.01, 0.49, 0.76, 1.0, 1.17, 1.32], _b)
assert _p == [0, 1, Fraction(3, 2), 2, Fraction(7, 3), Fraction(8, 3)], _p


MAX_BPM = 180  # quarter notes faster than this are rare in acoustic covers: it's the beat tracker counting 8ths


def fold_tempo(beats, downbeats):
    """If the beats are too fast (> MAX_BPM), keep every other beat: the half that holds more of the downbeats."""
    if len(beats) < 4 or 60 / float(np.median(np.diff(beats))) <= MAX_BPM:
        return list(beats)
    halves = [beats[0::2], beats[1::2]]
    score = [sum(min(abs(b - d) for b in h) < 0.05 for d in downbeats) for h in halves]
    return list(halves[int(score[1] > score[0])])


assert fold_tempo([0, 0.25, 0.5, 0.75, 1.0], [0.5]) == [0, 0.5, 1.0]  # 240 BPM -> 120
assert fold_tempo([0, 0.5, 1.0, 1.5], [0]) == [0, 0.5, 1.0, 1.5]       # 120 BPM: untouched


def to_seconds(positions, beats):
    """Positions in beats -> seconds on that beat grid (past the last beat: keep the last beat's spacing)."""
    out = []
    for p in positions:
        i = min(int(p), len(beats) - 2)
        out.append(beats[i] + float(p - i) * (beats[i + 1] - beats[i]))
    return out


assert to_seconds([F(0), F(3, 2), F(2)], [0, 0.5, 1.0]) == [0, 0.75, 1.0]


def durations(positions, end=None):
    """Each note lasts until the next one (or `end`). Positions in beats -> lengths in beats."""
    nxt = positions[1:] + [end if end is not None else positions[-1] + 1]
    return [b - a for a, b in zip(positions, nxt)]
