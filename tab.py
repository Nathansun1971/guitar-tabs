import argparse
import csv
import os
import subprocess

NOTE_NAMES = "C C# D D# E F F# G G# A A# B".split()
OPEN_STRINGS = [40, 45, 50, 55, 59, 64]  # standard tuning, low E -> high e, as MIDI numbers
MAX_FRET = 20
# shortcut: fixed velocity cutoff drops quiet overtones; tune per recording if real notes go missing
MIN_VELOCITY = 60

# cost weights: how much each kind of effort counts (only the ratios matter)
W_JUMP = 1.0     # per fret the hand moves
W_STRING = 0.25  # per string crossed
W_HEIGHT = 0.05  # per fret up the neck (0.3 pushed solos too low; tuned on GuitarSet dev)


def load_notes(path):
    """Read Basic Pitch's note-events CSV -> list of (start_s, midi), sorted by time."""
    with open(path) as f:
        rows = list(csv.reader(f))[1:]  # skip header
    return sorted((float(r[0]), int(r[2])) for r in rows if int(r[3]) >= MIN_VELOCITY)


def transcribe(audio_path):
    """Run Basic Pitch on an audio file -> same (start_s, midi) list as load_notes."""
    from basic_pitch.inference import predict  # slow import (loads the model), so only when needed
    import contextlib, io
    print(f"Transcribing {audio_path} ...")
    with contextlib.redirect_stdout(io.StringIO()):  # Basic Pitch prints debug spam
        _, _, events = predict(audio_path)
    # Basic Pitch gives amplitude 0-1; the CSV's "velocity" is that x 127
    return sorted((start, pitch) for start, _, pitch, amp, _ in events if round(127 * amp) >= MIN_VELOCITY)


def get_audio(source, start, length):
    """YouTube URL or local audio file -> path to a wav, cut to [start, start+length] if asked."""
    os.makedirs("audio/input", exist_ok=True)
    if source.startswith("http"):
        video_id = subprocess.run(["yt-dlp", "--print", "id", "--skip-download", source],
                                  check=True, capture_output=True, text=True).stdout.strip()
        source = f"audio/input/{video_id}.wav"
        if not os.path.exists(source):  # reuse earlier downloads
            subprocess.run(["yt-dlp", "-q", "-x", "--audio-format", "wav",
                            "-o", "audio/input/%(id)s.%(ext)s", video_id], check=True)
    if start == 0 and length is None:
        return source
    clip = f"{os.path.splitext(source)[0]}_{start:g}s_{length or 'end'}.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-i", source]
                   + (["-t", str(length)] if length else []) + [clip], check=True)
    return clip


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


def step_cost(prev_spot, hand, spot):
    """Cost of playing `spot` next, given the previous spot and where the hand is.
    hand = fret of the last fretted note (None before any). Returns (cost, new hand position)."""
    (sa, _), (sb, fb) = prev_spot, spot
    if fb == 0:                       # open string: no finger needed, the hand stays where it was
        jump, new_hand = 0, hand
    else:
        jump = abs(fb - hand) if hand is not None else 0
        new_hand = fb
    strings_crossed = abs(sb - sa)    # skipping strings is harder than neighbours
    return W_JUMP * jump + W_STRING * strings_crossed + W_HEIGHT * fb, new_hand


def path_cost(path):
    """Total cost of a whole path, tracking the hand the same way the DP does."""
    total, hand = 0, path[0][1] or None
    for a, b in zip(path, path[1:]):
        cost, hand = step_cost(a, hand, b)
        total += cost
    return total


def best_path(options_per_note):
    """Viterbi/DP: one spot per note, minimising the total cost over the whole song.
    DP state = (spot, hand position): the same spot can be reached with the hand in different places."""
    # layer[(spot, hand)] = (cheapest total cost to reach this state, previous state it came from)
    layers = [{(spot, spot[1] or None): (0, None) for spot in options_per_note[0]}]
    for options in options_per_note[1:]:
        layer = {}
        for (p, hand), (cost, _) in layers[-1].items():
            for spot in options:
                c, new_hand = step_cost(p, hand, spot)
                key = (spot, new_hand)
                if key not in layer or cost + c < layer[key][0]:
                    layer[key] = (cost + c, (p, hand))
        layers.append(layer)
    # cheapest final state, then follow the "came from" arrows backwards
    state = min(layers[-1], key=lambda k: layers[-1][k][0])
    path = [state]
    for layer in reversed(layers[1:]):
        state = layer[state][1]
        path.append(state)
    return [spot for spot, _ in reversed(path)]


# the 3-note hand example: G3, A3, C4 with 2 options each -> open G, G fret 2, B fret 1
assert best_path([[(3, 0), (2, 5)], [(3, 2), (2, 7)], [(4, 1), (3, 5)]]) == [(3, 0), (3, 2), (4, 1)]
# teleport check: fret 15 -> open string -> fret 3 still costs the 12-fret jump
assert step_cost((5, 0), 15, (5, 3))[0] == 12 * W_JUMP + 3 * W_HEIGHT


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
    ap = argparse.ArgumentParser(description="Audio -> guitar tab.")
    ap.add_argument("source", help="YouTube URL, audio file, or Basic Pitch note-events .csv")
    ap.add_argument("--start", type=float, default=0, help="seconds to skip (e.g. a talking intro)")
    ap.add_argument("--length", type=float, help="seconds to transcribe (default: to the end)")
    args = ap.parse_args()

    if args.source.endswith(".csv"):
        notes = load_notes(args.source)
    else:
        notes = transcribe(get_audio(args.source, args.start, args.length))

    # shortcut: one column per note, so a strummed chord shows as separate notes; group simultaneous notes later
    picks = best_path([opts for _, midi in notes if (opts := positions(midi))])
    for i in range(0, len(picks), 32):  # 32 notes per line so it fits the terminal
        print(render(picks[i:i + 32]) + "\n")
