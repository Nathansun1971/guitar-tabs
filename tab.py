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
    notes = load_notes("audio/output/clip_basic_pitch.csv")
    # shortcut: one column per note, so a strummed chord shows as separate notes; group simultaneous notes later
    picks = [pick_lowest(opts) for _, midi in notes if (opts := positions(midi))]
    print(render(picks))
