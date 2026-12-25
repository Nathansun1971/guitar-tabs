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
