import csv

NOTE_NAMES = "C C# D D# E F F# G G# A A# B".split()
OPEN_STRINGS = [40, 45, 50, 55, 59, 64]  # standard tuning, low E -> high e, as MIDI numbers
MAX_FRET = 20


def load_notes(path):
    """Read Basic Pitch's note-events CSV -> list of (start_s, midi), sorted by time."""
    with open(path) as f:
        rows = list(csv.reader(f))[1:]  # skip header
    # shortcut: fixed velocity cutoff drops quiet overtones; tune per recording if real notes go missing
    return sorted((float(r[0]), int(r[2])) for r in rows if int(r[3]) >= 60)


def note_name(midi):
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def positions(midi):
    """Every (string_index, fret) where this note can be played.
    string_index: 0 = low E ... 5 = high e.

    Example: positions(55) -> [(0, 15), (1, 10), (2, 5), (3, 0)]
    """
    result = []
    for string_index, open_note in enumerate(OPEN_STRINGS):
        fret = midi - open_note
        if 0 <= fret <= MAX_FRET:
            result.append((string_index, fret))
    return result


assert positions(55) == [(0, 15), (1, 10), (2, 5), (3, 0)]  # G3: the 4 spots from the fretboard diagram


def pick_lowest(options):
    """Naive rule: the spot with the lowest fret. Phase 2 replaces this with DP."""
    return min(options, key=lambda p: p[1])


assert pick_lowest(positions(55)) == (3, 0)  # G3 -> open G string


def move_cost(a, b):
    """Effort to go from spot a to spot b, each (string, fret)."""
    (sa, fa), (sb, fb) = a, b
    jump = 0 if fa == 0 or fb == 0 else abs(fb - fa)  # open strings need no fretting hand
    strings_crossed = abs(sb - sa)                      # skipping strings is harder than neighbours
    height = fb                                         # low on the neck is easier, esp. for beginners
    # shortcut: hand-picked weights, tune later by comparing against real tabs (GuitarSet)
    return 1.0 * jump + 0.5 * strings_crossed + 0.3 * height


def best_path(options_per_note):
    """Viterbi/DP: one spot per note, minimising the total move_cost over the whole song."""
    # best[i][spot] = (cheapest total cost to reach this spot, previous spot it came from)
    best = [{spot: (0, None) for spot in options_per_note[0]}]
    for options in options_per_note[1:]:
        prev = best[-1]
        best.append({
            spot: min((cost + move_cost(p, spot), p) for p, (cost, _) in prev.items())
            for spot in options
        })
    # cheapest final spot, then follow the "came from" arrows backwards
    spot = min(best[-1], key=lambda s: best[-1][s][0])
    path = [spot]
    for layer in reversed(best[1:]):
        spot = layer[spot][1]
        path.append(spot)
    return path[::-1]


# the 3-note hand example: G3, A3, C4 with 2 options each -> open G, G fret 2, B fret 1
assert best_path([[(3, 0), (2, 5)], [(3, 2), (2, 7)], [(4, 1), (3, 5)]]) == [(3, 0), (3, 2), (4, 1)]


def render(picks):
    """List of (string, fret) -> 6-line ASCII tab, one column per note."""
    lines = []
    for string in range(5, -1, -1):  # high e on top, like real tab
        row = "".join(
            (str(f) if s == string else "-" * len(str(f))) + "-"
            for s, f in picks
        )
        lines.append("eBGDAE"[5 - string] + "|-" + row + "|")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    notes = load_notes(sys.argv[1] if len(sys.argv) > 1 else "audio/output/clip_basic_pitch.csv")
    # shortcut: one column per note, so a strummed chord shows as separate notes; group simultaneous notes later
    options = [opts for _, midi in notes if (opts := positions(midi))]
    print("Naive (lowest fret):")
    print(render([pick_lowest(o) for o in options]))
    print("\nDP (least hand movement):")
    print(render(best_path(options)))
