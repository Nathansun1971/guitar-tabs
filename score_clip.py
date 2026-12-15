"""Score our tab for a recording against a text tab of what was really played.

python score_clip.py my_clip.m4a my_clip.txt            (any audio file; add --best / --listener ymt3 / --timbre)

The text tab has no timing, so notes are matched by ORDER, not by time: we line up our note sequence with the
tab's note sequence so that as many pitches as possible agree (alignment, like a spell-checker lining up two
words), then check if each matched note is on the same string+fret. Write the tab out in full (no "x4" repeats).

YouTube section: python score_clip.py "https://youtu.be/..." tabs/private/song.txt --start 0:07 --end 0:22
"""
import argparse

from tab import make_tab, group_notes, render, seconds
from tabparse import parse, midis, capo_of


def flatten_ours(notes, spots):
    """Our notes -> [(midi, (string, fret))] in playing order, chords low to high like the tab side."""
    out = []
    for g in group_notes(notes):
        out += sorted((notes[i][1], spots[i]) for i in g if spots[i] is not None)
    return out


def flatten_tab(columns):
    return [n for col, ms in zip(columns, midis(columns)) for n in sorted(zip(ms, col))]


def align(a, b):
    """Two pitch lists -> list of (i, j) pairs with a[i] == b[j], in order, as many as possible (longest common
    subsequence). Notes on one side with no partner are missed (tab side) or extra (our side)."""
    n, m = len(a), len(b)
    best = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best[i][j] = best[i + 1][j + 1] + 1 if a[i] == b[j] else max(best[i + 1][j], best[i][j + 1])
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            pairs.append((i, j)); i += 1; j += 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


assert align([60, 62, 64], [60, 61, 64]) == [(0, 0), (2, 2)]


def score(ours, truth):
    """-> dict of counts. ours/truth: [(midi, (string, fret))]."""
    pairs = align([m for m, _ in truth], [m for m, _ in ours])
    right = sum(truth[i][1] == ours[j][1] for i, j in pairs)
    return dict(tab_notes=len(truth), our_notes=len(ours), heard=len(pairs), right_spot=right)


def report(r):
    t = r["tab_notes"]
    print(f"tab notes {t}, our notes {r['our_notes']} ({r['our_notes'] - r['heard']} extra)")
    print(f"heard:        {r['heard'] / t:6.1%}   tab notes we found, right pitch")
    print(f"placement:    {r['right_spot'] / max(1, r['heard']):6.1%}   of those, on the tab's string+fret")
    print(f"end-to-end:   {r['right_spot'] / t:6.1%}   tab notes heard AND placed right")
    print(f"precision:    {r['heard'] / max(1, r['our_notes']):6.1%}   of OUR notes, how many are real tab notes (rest = junk)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Score our tab for a recording against the real tab (text file).")
    ap.add_argument("audio")
    ap.add_argument("tab", help="text file with the real tab, Ultimate Guitar style")
    ap.add_argument("--start", type=seconds, default=0, help="e.g. 0:07")
    ap.add_argument("--end", type=seconds, help="e.g. 0:22")
    ap.add_argument("--length", type=seconds)
    ap.add_argument("--listener", choices=("basic-pitch", "ymt3"), default="basic-pitch")
    ap.add_argument("--best", action="store_true")
    ap.add_argument("--separate", action="store_true")
    ap.add_argument("--timbre", action="store_true")
    ap.add_argument("--capo", type=int, help="capo fret (default: read 'Capo: N' from the tab file, else 0)")
    args = ap.parse_args()
    if args.end is not None:
        args.length = args.end - args.start
        assert args.length > 0, "--end must be after --start"
    if args.best:
        args.listener, args.timbre = "ymt3", True
    text = open(args.tab).read()
    truth = flatten_tab(parse(text))
    assert truth, f"no tab found in {args.tab}"
    capo = capo_of(text) if args.capo is None else args.capo
    print(f"capo: {capo}" + (" (read from the tab file)" if args.capo is None and capo else ""))
    notes, spots = make_tab(args.audio, args.start, args.length, args.listener, args.separate, args.timbre, capo=capo)
    columns = [[spots[i] for i in g] for g in group_notes(notes)]
    print("our tab:\n")
    for i in range(0, len(columns), 32):
        print(render(columns[i:i + 32]) + "\n")
    report(score(flatten_ours(notes, spots), truth))
