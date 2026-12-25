"""Name the chords in a tab (Cmaj7, G6/B, Am...), like the chord names above a real tab.

How: split the song into half-bars. In each one, count which note names (pitch classes: C, C#, ... B) were played,
the lowest note counting extra (it's the bass). Then try every chord "recipe" on every root (12 x recipes) and
score it: + for each played note the chord contains, - for played notes it doesn't, - for chord notes nobody
played, - a little for fancier chords. The best wins. If the bass isn't the root, it's a slash chord (G6/B).
A chord only gets written when it changes. Names use the capo-relative shapes, like tabs do ("capo 2, play G").
"""
from fractions import Fraction as F

NOTE = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# suffix -> (intervals above the root in semitones, fanciness cost)
RECIPES = {"": ({0, 4, 7}, 0.0), "m": ({0, 3, 7}, 0.0), "5": ({0, 7}, 0.6),
           "7": ({0, 4, 7, 10}, 0.3), "maj7": ({0, 4, 7, 11}, 0.3), "m7": ({0, 3, 7, 10}, 0.3),
           "6": ({0, 4, 7, 9}, 0.4), "sus2": ({0, 2, 7}, 0.4), "sus4": ({0, 5, 7}, 0.4),
           "add9": ({0, 2, 4, 7}, 0.5), "dim": ({0, 3, 6}, 0.5)}
W_EXTRA = 1.2     # cost per played note (weight) that isn't in the chord
W_MISSING = 0.6   # cost per chord note nobody played
W_BASS = 1.0      # extra weight on the lowest note
SPLIT = 2.0       # a bar gets two chords only if that fits the halves this much better
KEEP = 1.0        # keep the previous chord if it scores within this of the best (stops flickering)


def _weights(midis, bass):
    w = [0.0] * 12
    for m in midis:
        w[m % 12] += 1
    w[bass] += W_BASS
    return w


def _score(w, root, recipe, bass):
    tones, fancy = RECIPES[recipe]
    pcs = {(root + i) % 12 for i in tones}
    s = sum(w[p] for p in pcs) - W_EXTRA * sum(w[p] for p in range(12) if p not in pcs)
    s -= W_MISSING * sum(1 for p in pcs if w[p] == 0) + fancy
    return s + (0.5 if root == bass else 0)  # root in the bass is the usual case


def _name(root, recipe, bass):
    # a 7th or 9th as the lowest note is usually a melody note passing by, not an inversion: no slash then
    slash = bass != root and (bass - root) % 12 not in (2, 10, 11)
    return NOTE[root] + recipe + ("/" + NOTE[bass] if slash else "")


def name_segment(midis, prev=None, bass=None):
    """midis played in one stretch -> (chord name, its (root, recipe)) or None if too few notes to tell.
    bass: pitch class of the bass; default = the lowest note (callers pass the lowest note at the START of the
    stretch: a passing low note in the middle of a bar isn't the chord's bass)."""
    if len({m % 12 for m in midis}) < 2:
        return None
    bass = min(midis) % 12 if bass is None else bass
    w = _weights(midis, bass)
    best = max(((r, rc) for r in range(12) for rc in RECIPES), key=lambda c: _score(w, *c, bass))
    if prev and _score(w, *prev, bass) >= _score(w, *best, bass) - KEEP:
        best = prev
    return _name(*best, bass), best


def _best(notes, a, b, prev):
    """Chord for beats [a, b): bass = lowest note in the stretch's first beat that has notes."""
    midis = [m for p, m in notes if a <= p < b]
    if not midis:
        return None
    first = int(min(p for p, m in notes if a <= p < b))
    named = name_segment(midis, prev, min(m for p, m in notes if first <= p < first + 1) % 12)
    if named is None:
        return None
    w = _weights(midis, min(m for p, m in notes if first <= p < first + 1) % 12)
    return named, w, min(m for p, m in notes if first <= p < first + 1) % 12


def name_chords(notes, bars):
    """notes: [(position in beats (Fraction), midi)]; bars: lists of beat indices (notation.bars_from).
    -> [(position in beats, chord name)] at each change. One chord per bar, unless the two halves of a 4/4 bar
    clearly want different chords (splitting must gain SPLIT points)."""
    out, prev, last_name = [], None, None
    for bar in bars:
        a, b = bar[0], bar[-1] + 1
        whole = _best(notes, a, b, prev)
        pieces = [(a, b)]
        if whole and len(bar) == 4:
            halves = [(a, a + 2), (a + 2, b)]
            hb = [_best(notes, x, y, prev) for x, y in halves]
            if all(hb):
                gain = sum(_score(h[1], *h[0][1], h[2]) - _score(h[1], *whole[0][1], h[2]) for h in hb)
                if gain > SPLIT and hb[0][0][0] != hb[1][0][0]:
                    pieces = halves
        for x, y in pieces:
            got = _best(notes, x, y, prev)
            if got is None:
                continue
            (name, prev), _, _ = got
            if name != last_name:
                out.append((min(p for p, m in notes if x <= p < y), name))  # on the first note of the stretch
                last_name = name
    return out


assert name_segment([48, 52, 55, 60, 64])[0] == "C"           # open C chord
assert name_segment([45, 52, 57, 60, 64])[0] == "Am"          # open Am
assert name_segment([48, 52, 55, 59])[0] == "Cmaj7"
assert name_segment([47, 55, 62, 67])[0] == "G/B"             # G with B in the bass
assert name_chords([(F(0), 48), (F(1, 2), 52), (F(1), 55), (F(2), 45), (F(5, 2), 52), (F(3), 60)],
                   [[0, 1, 2, 3]]) == [(F(0), "C"), (F(2), "Am")]
