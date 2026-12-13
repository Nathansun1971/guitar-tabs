"""python eval.py -> how often we pick the same string+fret as the real GuitarSet guitarist.

Dev set = players 00-04 (look at it as much as you like while improving the cost).
Test set = player 05: only run with --test for a final, honest number. Tuning on it would be cheating.
"""
import glob
import json
import os
import sys
from tab import OPEN_STRINGS, positions, pick_lowest, assign

TEST_PLAYER = "05"


def load_truth(path):
    """GuitarSet .jams -> time-sorted list of (time, midi, (string, fret)) as the human actually played it."""
    notes = []
    for ann in json.load(open(path))["annotations"]:
        if ann["namespace"] == "note_midi":  # one annotation per string, recorded by a per-string pickup
            string = int(ann["annotation_metadata"]["data_source"])
            for obs in ann["data"]:
                midi = round(obs["value"])  # values are fractional because of bends/vibrato
                notes.append((obs["time"], midi, (string, midi - OPEN_STRINGS[string])))
    notes.sort()
    return [n for n in notes if n[2] in positions(n[1])]


def score(files):
    """-> {method: {style: [correct, total]}}"""
    results = {m: {"solo": [0, 0], "comp": [0, 0]} for m in ("naive", "dp")}
    for path in files:
        truth = load_truth(path)
        if not truth:
            continue
        style = "solo" if path.endswith("_solo.jams") else "comp"
        human = [spot for _, _, spot in truth]
        naive = [pick_lowest(positions(midi)) for _, midi, _ in truth]
        dp = [spot for group in assign([(t, midi) for t, midi, _ in truth]) for _, spot in group]
        for method, pred in (("naive", naive), ("dp", dp)):
            results[method][style][0] += sum(p == h for p, h in zip(pred, human))
            results[method][style][1] += len(human)
    return results


def player_acc(files, player):
    r = score([f for f in files if os.path.basename(f)[:2] == player])["dp"]
    (sc, st), (cc, ct) = r["solo"], r["comp"]
    return (sc + cc) / (st + ct)


if __name__ == "__main__":
    test = "--test" in sys.argv
    files = sorted(f for f in glob.glob("data/guitarset/*.jams")
                   if (os.path.basename(f)[:2] == TEST_PLAYER) == test)
    if not files:
        sys.exit("No GuitarSet files in data/guitarset/ - see README for the download.")
    results = score(files)
    print(f"{'TEST' if test else 'DEV'} set: {len(files)} recordings\n")
    print(f"{'method':8} {'solo':>8} {'comp':>8} {'all':>8}")
    for method, by_style in results.items():
        (sc, st), (cc, ct) = by_style["solo"], by_style["comp"]
        print(f"{method:8} {sc / st:8.1%} {cc / ct:8.1%} {(sc + cc) / (st + ct):8.1%}")
    print(f"\n% of notes placed on the same string+fret as the real guitarist ({st + ct} notes)")
    # a real improvement should show up for most players, not just in the average
    print("\nDP by player: " + "  ".join(
        f"{p} {player_acc(files, p):.1%}" for p in sorted({os.path.basename(f)[:2] for f in files})))
