"""Split a tab into its layers: STRUMS (3+ notes hit together) and the LINE (single notes / pairs in between:
melody, bass walk, picked fills). A song like Coldplay's Sparks mixes both; shown together it reads as a mess.

Checked on GuitarSet's true notes (tools: see journal Dec 25): in single-note solos only 2% of notes land in a
strum; in strumming accompaniment 69% do (the rest are bass notes and picked bits, which really are the line).
"""
STRUM_WINDOW = 0.08  # s: a strum sweeps across the strings, so its notes start up to ~80 ms apart
MIN_STRUM = 3        # notes


def split_layers(notes):
    """notes: time-sorted [(start_s, midi, ...)] -> one label per note: "strum" or "line"."""
    labels = ["line"] * len(notes)
    k = 0
    while k < len(notes):
        j = k
        while j + 1 < len(notes) and notes[j + 1][0] - notes[k][0] <= STRUM_WINDOW:
            j += 1
        if j - k + 1 >= MIN_STRUM:
            for i in range(k, j + 1):
                labels[i] = "strum"
        k = j + 1
    return labels


assert split_layers([(0, 40), (0.02, 45), (0.04, 50), (0.5, 64), (1.0, 62)]) == ["strum"] * 3 + ["line"] * 2


def strum_directions(notes, spots, labels):
    """{i: "d" or "u"} for notes in a strum whose direction shows in the timing: a downstrum hits the low strings
    first, an upstrum the high ones. Uses the sign of the time-vs-string covariance (strings 0 = low E .. 5).
    Checked on Coldplay's Sparks: on the beat 33 down / 2 up, on the "and" 40 up / 1 down, the way people strum.
    Strums with every note at the same instant get nothing (no evidence)."""
    out, group = {}, []

    def close(g):
        if len(g) < MIN_STRUM:
            return
        ts, ss = [notes[i][0] for i in g], [spots[i][0] for i in g]
        mt, ms = sum(ts) / len(g), sum(ss) / len(g)
        cov = sum((a - mt) * (b - ms) for a, b in zip(ts, ss))
        if cov:
            out.update({i: "d" if cov > 0 else "u" for i in g})

    for i, (t, *_) in enumerate(notes):
        if labels[i] != "strum" or spots[i] is None:
            continue
        if group and t - notes[group[0]][0] > STRUM_WINDOW:
            close(group)
            group = []
        group.append(i)
    close(group)
    return out


assert strum_directions([(0, 40), (0.01, 45), (0.02, 50), (0.5, 50), (0.51, 45), (0.52, 40)],
                        [(0, 0), (1, 0), (2, 0), (2, 0), (1, 0), (0, 0)], ["strum"] * 6) == {0: "d", 1: "d", 2: "d", 3: "u", 4: "u", 5: "u"}
