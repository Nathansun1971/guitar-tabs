"""Snapped notes -> alphaTex, alphaTab's text format for tabs (https://alphatab.net/docs/alphatex/introduction).

alphaTex basics:  3.2.8 = fret 3 on string 2, an eighth note.  (0.1 2.3).4 = a chord, a quarter note.
  r.4 = a quarter rest.  {d} = dotted.  {tu 3} = triplet.  | = bar line.  \\ts 3 4 = time signature for a bar.
  alphaTex strings count from the high e (1) down to low E (6); ours count up from low E (0).

Each beat is written on its own: the notes in it last until the next note in the same beat or the beat's end
(shortcut: a note never rings across a beat line in the notation; real tabs would tie or lengthen it).
"""
import math
from fractions import Fraction as F

import numpy as np

HIT_STRINGS = (0, 1, 2)  # a slap is written as dead notes (x) on the low E, A and D strings

# (slots per beat, slots long) -> alphaTex duration
DUR = {(1, 1): "4",
       (2, 1): "8", (2, 2): "4",
       (4, 1): "16", (4, 2): "8", (4, 3): "8 {d}", (4, 4): "4",
       (3, 1): "8 {tu 3}", (3, 2): "4 {tu 3}", (3, 3): "4"}


def _beat_tokens(events):
    """events: [(fraction in [0,1), [(string, fret), ...])] for one beat -> alphaTex tokens filling one beat."""
    if not events:
        return ["r.4"]
    d = math.lcm(*(f.denominator for f, _ in events))
    if d not in (1, 2, 3, 4):  # mixed triplets + 16ths (rare): round to the 16th grid
        merged = {}
        for f, notes in events:
            merged.setdefault(min(F(round(f * 4), 4), F(3, 4)), []).extend(notes)
        events, d = sorted(merged.items()), 4
        d = math.lcm(*(f.denominator for f, _ in events))
    slots = [int(f * d) for f, _ in events]
    out = []
    if slots[0] > 0:
        out.append(f"r.{DUR[(d, slots[0])]}")
    for k, (s, (_, notes)) in enumerate(zip(slots, events)):
        length = (slots[k + 1] if k + 1 < len(slots) else d) - s
        out.append(f"{_chord(notes)}.{DUR[(d, length)]}")
    return out


def _chord(notes):
    by_string = {}
    for s, f, *fx in notes:  # fx: optional "h" = hammer-on/pull-off starts here (alphaTab draws H or P)
        by_string.setdefault(s, (f, fx))  # one note per string
    parts = [f"{f}.{6 - s}" + "".join(f"{{{e}}}" for e in fx) for s, (f, fx) in sorted(by_string.items(), reverse=True)]
    return parts[0] if len(parts) == 1 else "(" + " ".join(parts) + ")"


assert _beat_tokens([(F(0), [(0, 3)]), (F(1, 2), [(5, 0)])]) == ["3.6.8", "0.1.8"]
assert _beat_tokens([(F(1, 4), [(1, 2)])]) == ["r.16", "2.5.8 {d}"]
assert _beat_tokens([(F(0), [(3, 2, "h")]), (F(1, 2), [(3, 4)])]) == ["2.3{h}.8", "4.3.8"]  # 2h4 on the G string
assert _beat_tokens([(F(0), [(2, 0), (3, 2)]), (F(2, 3), [(4, 1)])]) == ["(2.3 0.4).4 {tu 3}", "1.2.8 {tu 3}"]


def bars_from(n_beats, beats, downbeats, default=4):
    """Split beat indices 0..n_beats-1 into REGULAR bars: one meter for the whole clip (3 or 4 beats, whichever
    Beat This!'s downbeats agree with more), anchored where it matches the most downbeats. Uneven playing makes
    the raw downbeats jump around (2/4, 7/4...); a real tab keeps one time signature."""
    idx = sorted({int(np.argmin([abs(b - d) for b in beats])) for d in downbeats}) if downbeats else []
    best = (-1, default, 0)
    for per_bar in (4, 3):
        for phase in range(per_bar):
            hits = sum((i - phase) % per_bar == 0 for i in idx)
            if hits > best[0] + (0 if per_bar == 4 else 1):  # ties (and near-ties) go to 4/4, the usual meter
                best = (hits, per_bar, phase)
    _, per_bar, phase = best
    bars = [list(range(0, phase))] if phase else []  # pickup before the first full bar
    bars += [list(range(a, min(a + per_bar, n_beats))) for a in range(phase, n_beats, per_bar)]
    return [b for b in bars if b]


assert bars_from(10, list(range(10)), [1, 5]) == [[0], [1, 2, 3, 4], [5, 6, 7, 8], [9]]
assert bars_from(9, list(range(9)), [0, 3, 6]) == [[0, 1, 2], [3, 4, 5], [6, 7, 8]]  # waltz
assert bars_from(9, list(range(9)), [0, 2, 3, 7]) == [[0, 1, 2], [3, 4, 5, 6], [7, 8]]  # noisy: 4/4 on beats 3, 7


def _with_effect(token, effect):
    """Add a beat effect: 3.2.8 -> 3.2.8 {bd}; 3.2.8 {d} -> 3.2.8 {d bd}."""
    return token[:-1] + f" {effect}}}" if token.endswith("}") else token + f" {{{effect}}}"


def _with_chord(token, name):
    """Add a chord name above a beat: 3.2.8 -> 3.2.8 {ch "C"}; 3.2.8 {d} -> 3.2.8 {d ch "C"}."""
    return _with_effect(token, f'ch "{name}"')


assert _with_chord("3.2.8", "C") == '3.2.8 {ch "C"}' and _with_chord("3.2.8 {d}", "Am") == '3.2.8 {d ch "Am"}'


def alphatex(notes, beats, downbeats, bpm=None, capo=0, title="Generated tab", chords=None, strums=None):
    """notes: [(position in beats (Fraction), string, fret[, "h"])]; beats: the beat times those positions count from.
    chords: optional {position: "Cmaj7"} (chords.py), written above the note at that position.
    strums: optional {position: "d" or "u"} (layers.strum_directions): a strum arrow, and alphaTab's player
    sweeps the strings in that direction instead of hitting them all at once."""
    if not notes:
        return f'\\title "{title}"\n.\nr.1 |'
    groups = {}
    for p, s, f, *fx in notes:
        groups.setdefault(p, []).append((s, f, *fx))
    n_beats = int(max(groups)) + 1
    per_beat = [[] for _ in range(n_beats)]
    for p, chord in sorted(groups.items()):
        per_beat[int(p)].append((p - int(p), chord))
    bars = bars_from(n_beats, beats, downbeats)
    lines, ts = [], None
    for bar in bars:
        head = f"\\ts {len(bar)} 4 " if len(bar) != ts else ""
        ts = len(bar)
        tokens = []
        for i in bar:
            beat = _beat_tokens(per_beat[i])
            # match chord positions to this beat's tokens: tokens for notes come in time order after an optional rest
            note_tokens = [k for k, t in enumerate(beat) if not t.startswith("r.")]
            for (frac, _), k in zip(per_beat[i], note_tokens):
                way = (strums or {}).get(i + frac)
                if way:
                    beat[k] = _with_effect(beat[k], "bd" if way == "d" else "bu")
                name = (chords or {}).get(i + frac)
                if name:
                    beat[k] = _with_chord(beat[k], name)
            tokens += beat
        lines.append(head + " ".join(tokens) + " |")
    meta = [f'\\title "{title}"'] + ([f"\\tempo {bpm}"] if bpm else []) + ([f"\\capo {capo}"] if capo else [])
    return "\n".join(meta) + "\n.\n" + "\n".join(lines)
