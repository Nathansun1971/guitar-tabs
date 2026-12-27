import argparse
import csv
import math
import os
import subprocess

NOTE_NAMES = "C C# D D# E F F# G G# A A# B".split()
OPEN_STRINGS = [40, 45, 50, 55, 59, 64]  # standard tuning, low E -> high e, as MIDI numbers
MAX_FRET = 20
# shortcut: fixed velocity cutoff drops quiet overtones; tune per recording if real notes go missing
MIN_VELOCITY = 45  # tuned with Basic Pitch settings below (was 60)
STRONG_VELOCITY = 55  # quieter notes are kept but can't steer the hand (assign_two_pass). 60 -> 55: best or tied on GuitarSet and Kenneth covers (tools/two_pass_check.py)
# Basic Pitch's own settings, tuned by `python audio_eval.py tune` on GuitarSet mic audio (defaults 0.5, 0.3, 11)
ONSET_THRESH = 0.6   # how sure it must be that a note STARTS here (0-1)
FRAME_THRESH = 0.2   # how sure it must be that a note is still SOUNDING (0-1)
MIN_NOTE_LEN = 6     # shortest note kept, in frames (1 frame = 11.6 ms, so 6 = 70 ms; default 11 = 128 ms cut fast notes)

# cost weights: how much each kind of effort counts (only the ratios matter). Learned by `python tune.py learn`.
W_JUMP = 1.95    # per fret the hand moves
W_STRING = 0.39  # per string crossed
W_HEIGHT = 0.001  # per fret up the neck: only a tie-breaker now. 0.04 biased picks low (79% of errors were too low)
W_SPAN = 1.0     # per fret between lowest and highest fretted finger in a shape
W_HIGH = 0.5     # per fret above HIGH_FROM. Fixed Sweet Child 0/16 -> 16/16; GuitarSet 75.0 -> 75.7, Guitar-TECHS 54.5 -> 56.6
HIGH_FROM = 12
W_HINT = 1.0     # per fret from the player's hint, first HINT_SECONDS; half that for a whole-clip hint (tools/hint_eval.py)
HINT_SECONDS = 3.0
W_NN = 1         # per unit of NN "surprise" (-log probability) when a trained model is used (neural.py)

CHORD_WINDOW = 0.05  # notes starting within 50 ms of each other are played together (one hand shape)
MAX_SPAN = 4         # a hand shape can't cover more than this many frets (fret 5 to 9 = span 4)
REACH = 2            # index finger at fret h reaches h..h+2 without moving the hand (tuned on dev: 0-5 tried)


def load_notes(path, with_amp=False):
    """Read Basic Pitch's note-events CSV -> list of (start_s, midi), sorted by time (+ amplitude 0-1 if asked)."""
    with open(path) as f:
        rows = list(csv.reader(f))[1:]  # skip header
    notes = sorted((float(r[0]), int(r[2]), int(r[3]) / 127) for r in rows if int(r[3]) >= MIN_VELOCITY)
    return notes if with_amp else [(t, m) for t, m, _ in notes]


def transcribe(audio_path, with_amp=False):
    """Run Basic Pitch on an audio file -> same (start_s, midi) list as load_notes."""
    from basic_pitch.inference import predict  # slow import (loads the model), so only when needed
    import contextlib, io
    print(f"Transcribing {audio_path} ...")
    with contextlib.redirect_stdout(io.StringIO()):  # Basic Pitch prints debug spam
        raw, _, _ = predict(audio_path)
    return notes_from_raw(raw["note"], raw["onset"], with_amp)


DEMUCS_PYTHON = "third_party/demucs-venv/bin/python"  # Demucs (Meta, MIT) lives in its own venv too


def separate_guitar(wav):
    """Demucs htdemucs_6s: split a band recording and keep only the guitar track. -> path to <name>_guitar.wav.
    Reuses an earlier split of the same file."""
    out = "audio/output/demucs"
    name = os.path.splitext(os.path.basename(wav))[0]
    # unique name: Demucs always writes "guitar.wav", and the YourMT3+ cache is keyed by file name
    final = os.path.join(out, "htdemucs_6s", name, name + "_guitar.wav")
    if not os.path.exists(final):
        subprocess.run([DEMUCS_PYTHON, "-m", "demucs", "-n", "htdemucs_6s", "--two-stems", "guitar", "-o", out, wav],
                       check=True, capture_output=True)
        os.replace(os.path.join(out, "htdemucs_6s", name, "guitar.wav"), final)
    return final


YMT3_PYTHON = "third_party/ymt3-venv/bin/python"  # YourMT3+ lives in its own venv (see tools/ymt3_transcribe.py)


def drop_unison_repeats(notes):
    """Time-sorted (start_s, midi, ...) notes -> same list without a 2nd copy of a pitch starting within CHORD_WINDOW
    of the 1st. YourMT3+ sometimes reports one note twice (e.g. as 2 guitar programs); two copies of one pitch at
    once can only be played on 2 strings, which dragged the hand 5 frets up (Bad Romance: placement 54% -> see journal)."""
    kept = []
    for n in notes:
        if not any(k[1] == n[1] and n[0] - k[0] <= CHORD_WINDOW for k in kept[-8:]):
            kept.append(n)
    return kept


assert drop_unison_repeats([(0, 64), (0.01, 64), (0.02, 60), (0.5, 64)]) == [(0, 64), (0.02, 60), (0.5, 64)]


def transcribe_ymt3(audio_path, with_amp=False):
    """YourMT3+ instead of Basic Pitch -> same (start_s, midi) list. It gives no loudness, so every note counts
    as confident (amplitude 1.0). Measured on GuitarSet progression 3: see audio_eval.py compare."""
    out_dir = "audio/output/ymt3"
    print(f"Transcribing {audio_path} with YourMT3+ ...")
    subprocess.run([YMT3_PYTHON, "tools/ymt3_transcribe.py", out_dir, audio_path], check=True, capture_output=True)
    with open(os.path.join(out_dir, os.path.splitext(os.path.basename(audio_path))[0] + ".csv")) as f:
        # keep guitar instruments only (General MIDI programs 24-31); YourMT3+ also reports vocals, bass, ...
        notes = sorted((float(t), int(m), 1.0) for t, m, prog in csv.reader(f) if positions(int(m)) and 24 <= int(prog) <= 31)
    notes = drop_unison_repeats(notes)
    return notes if with_amp else [(t, m) for t, m, _ in notes]


def notes_from_raw(frames, onsets, with_amp=False):
    """Basic Pitch's raw grids (time x 88 pitches: "is a note sounding?" and "does a note start?", 0-1)
    -> (start_s, midi) notes, using the settings above. Shared by tab.py and audio_eval.py."""
    from basic_pitch.note_creation import output_to_notes_polyphonic, model_frames_to_time
    events = output_to_notes_polyphonic(frames, onsets, onset_thresh=ONSET_THRESH, frame_thresh=FRAME_THRESH,
                                        infer_onsets=True, min_note_len=MIN_NOTE_LEN, min_freq=None,
                                        max_freq=None, melodia_trick=True)
    times = model_frames_to_time(frames.shape[0])
    # amplitude is 0-1; "velocity" is that x 127. Notes no guitar string can play are dropped too.
    notes = sorted((float(times[s]), int(p), float(amp)) for s, _, p, amp in events
                   if round(127 * amp) >= MIN_VELOCITY and positions(int(p)))
    return notes if with_amp else [(t, m) for t, m, _ in notes]


def get_audio(source, start, length):
    """YouTube URL or local audio file -> path to a wav, cut to [start, start+length] if asked."""
    os.makedirs("audio/input", exist_ok=True)
    if source.startswith("http"):
        video_id = subprocess.run(["yt-dlp", "--no-playlist", "--print", "id", "--skip-download", source],
                                  check=True, capture_output=True, text=True).stdout.strip()
        source = f"audio/input/{video_id}.wav"
        if not os.path.exists(source):  # reuse earlier downloads
            subprocess.run(["yt-dlp", "-q", "--no-playlist", "-x", "--audio-format", "wav",
                            "-o", "audio/input/%(id)s.%(ext)s", video_id], check=True)
    if start == 0 and length is None:
        return source
    clip = f"{os.path.splitext(source)[0]}_{start:g}s_{length or 'end'}.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-i", source, "-map", "0:a:0"]  # 1st audio track
                   + (["-t", str(length)] if length else []) + [clip], check=True)
    return clip


def seconds(text):
    """'1:05' or '65' or '1:02:03' -> seconds, so times can be copied straight from YouTube."""
    total = 0.0
    text = str(text).strip().lower().rstrip("s").strip()  # "30s" -> "30"
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


assert seconds("1:05") == 65 and seconds("7") == 7 and seconds("1:00:00") == 3600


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


def fingers_ok(shape):
    """Can one hand hold this shape? Each fretted note needs a finger, except notes on the lowest fret can share
    the index finger as a barre when no open string sits between them. Max 4 fingers, and 4 fingers can't also
    stretch 5 frets. Catches e.g. G2-D3-A3 at frets 3-5-7 plus G4 at fret 3 on the high e with open G and B
    in the middle (needs a finger on fret 3 on both sides of the 5 and 7)."""
    fretted = [(s, f) for s, f in shape if f]
    if len(fretted) < 2:
        return True
    lo = min(f for _, f in fretted)
    low_strings = [s for s, f in fretted if f == lo]
    opens = [s for s, f in shape if not f]
    barre = not any(min(low_strings) < s < max(low_strings) for s in opens)
    fingers = len(fretted) - (len(low_strings) - 1 if barre else 0)
    span = max(f for _, f in fretted) - lo
    return fingers <= 4 and not (fingers == 4 and span >= 4)


assert fingers_ok(((0, 1), (1, 3), (2, 3), (3, 2), (4, 1), (5, 1)))      # F barre chord
assert fingers_ok(((1, 3), (2, 2), (3, 0), (4, 1), (5, 0)))              # open C
assert not fingers_ok(((0, 3), (1, 5), (2, 7), (3, 0), (4, 0), (5, 3)))  # the impossible G chord from the app


def shapes(midis):
    """Every playable hand shape for notes sounding together: one spot per note,
    each on a different string, fretted notes within MAX_SPAN frets. A single note -> its positions."""
    out = []

    def build(i, used, chosen, lo, hi):
        if i == len(midis):
            out.append(tuple(chosen))
            return
        for s, f in positions(midis[i]):
            if s in used:
                continue  # one note per string
            nlo, nhi = (min(lo, f), max(hi, f)) if f else (lo, hi)
            if f and nhi - nlo > MAX_SPAN:
                continue  # too wide for one hand
            build(i + 1, used | {s}, chosen + [(s, f)], nlo, nhi)

    build(0, frozenset(), [], 99, -1)
    return [sh for sh in out if fingers_ok(sh)]


assert shapes([55]) == [((0, 15),), ((1, 10),), ((2, 5),), ((3, 0),)]
assert ((1, 3), (2, 2), (3, 0), (4, 1), (5, 0)) in shapes([48, 52, 55, 60, 64])  # open C chord
assert all(len({s for s, _ in sh}) == 5 for sh in shapes([48, 52, 55, 60, 64]))  # never two notes on one string


FEATURES = ("jump", "strings", "height", "span", "high")


def step_features(prev_shape, hand, shape):
    """What makes playing `shape` after `prev_shape` hard, as numbers (see FEATURES).
    hand = fret under the index finger (None before any fretted note). The hand covers hand..hand+REACH,
    so notes inside that window need fingers, not a hand move. Returns (features, new hand position)."""
    fretted = [f for _, f in shape if f > 0]
    if not fretted:                   # all open strings: no fingers needed, the hand stays where it was
        top = max(f for _, f in shape)
        return (0, strings_between(prev_shape, shape), top, 0, max(0, top - HIGH_FROM)), hand
    lo, hi = min(fretted), max(fretted)
    if hand is None:
        new_hand = lo
    elif lo < hand:                   # below the window: slide down so the index finger lands on lo
        new_hand = lo
    elif hi > hand + REACH:           # above the window: slide up just enough for the pinky to reach hi
        new_hand = min(lo, hi - REACH)
    else:                             # inside the window: just use another finger
        new_hand = hand
    jump = abs(new_hand - hand) if hand is not None else 0
    span = hi - lo
    return (jump, strings_between(prev_shape, shape), hi, span, max(0, hi - HIGH_FROM)), new_hand


def strings_between(prev_shape, shape):
    """Strings crossed, measured from each shape's lowest string."""
    return abs(min(s for s, _ in shape) - min(s for s, _ in prev_shape))


def weights():
    return (W_JUMP, W_STRING, W_HEIGHT, W_SPAN, W_HIGH)


def step_cost(prev_shape, hand, shape):
    """Cost = features x weights. Returns (cost, new hand position)."""
    feats, new_hand = step_features(prev_shape, hand, shape)
    return sum(f * w for f, w in zip(feats, weights())), new_hand


def first_hand(shape):
    return min((f for _, f in shape if f > 0), default=None)


def path_features(path):
    """Summed features over a sequence of shapes, tracking the hand the same way the DP does."""
    total, hand = [0] * len(FEATURES), first_hand(path[0])
    for a, b in zip(path, path[1:]):
        feats, hand = step_features(a, hand, b)
        total = [t + f for t, f in zip(total, feats)]
    return total


def path_cost(path):
    return sum(f * w for f, w in zip(path_features(path), weights()))


W_RESPOT = 1.0  # cost per note in both chords that changes spot (respots). tools/shape_check.py: Sparks flips 44 -> 40, accuracy flat


def respots(prev_shape, shape):
    """Shape memory: how many pitches of `shape` were also in `prev_shape` but now sit on a different spot.
    A player holds one chord shape and strums parts of it; a pitch jumping to another string between two strums of
    the same chord is a fingering change nobody makes (Coldplay's Sparks: F#3 on D4, then on A9)."""
    before = {OPEN_STRINGS[s] + f: (s, f) for s, f in prev_shape}
    return sum(1 for s, f in shape if OPEN_STRINGS[s] + f in before and before[OPEN_STRINGS[s] + f] != (s, f))


assert respots(((2, 4), (3, 3)), ((1, 9), (3, 3))) == 1  # F#3 moved from D4 to A9; A#3 stayed on G3


def best_path(options_per_step, shape_cost=None):
    """Viterbi/DP: one shape per step (a note or a chord), minimising the total cost over the whole song.
    DP state = (shape, hand position): the same shape can be reached with the hand in different places.
    shape_cost(step, shape) -> extra cost for using that shape at that step (e.g. the NN's opinion)."""
    extra = shape_cost or (lambda k, sh: 0)
    # layer[(shape, hand)] = (cheapest total cost to reach this state, previous state it came from)
    # the first shape pays its own costs too (span, high frets), as if arriving from nowhere
    layers = [{(sh, first_hand(sh)): (step_cost(sh, first_hand(sh), sh)[0] + extra(0, sh), None)
               for sh in options_per_step[0]}]
    for k, options in enumerate(options_per_step[1:], 1):
        layer = {}
        for (prev, hand), (cost, _) in layers[-1].items():
            for sh in options:
                c, new_hand = step_cost(prev, hand, sh)
                c += extra(k, sh) + W_RESPOT * respots(prev, sh)
                key = (sh, new_hand)
                if key not in layer or cost + c < layer[key][0]:
                    layer[key] = (cost + c, (prev, hand))
        layers.append(layer)
    # cheapest final state, then follow the "came from" arrows backwards
    state = min(layers[-1], key=lambda k: layers[-1][k][0])
    path = [state]
    for layer in reversed(layers[1:]):
        state = layer[state][1]
        path.append(state)
    return [sh for sh, _ in reversed(path)]


def single(options):
    """Single-note options [(s, f), ...] -> one-note shapes, for when there are no chords."""
    return [(spot,) for spot in options]


# the 3-note hand example: G3, A3, C4 with 2 options each. With the reach window the hand can park
# at fret 5 and never move: D fret 5, D fret 7, G fret 5
assert best_path([single([(3, 0), (2, 5)]), single([(3, 2), (2, 7)]), single([(4, 1), (3, 5)])]) \
    == [((2, 5),), ((2, 7),), ((3, 5),)]
# teleport check: fret 15 -> open string -> fret 3 still costs the 12-fret jump
assert step_features(((5, 0),), 15, ((5, 3),))[0][0] == 12
# reach window: index at 5 covers 5..7, so fret 7 needs no hand move but fret 10 shifts the hand to 8
assert step_features(((2, 5),), 5, ((2, 7),)) == ((0, 0, 7, 0, 0), 5)
assert step_features(((2, 5),), 5, ((2, 10),)) == ((3, 0, 10, 0, 0), 8)
assert step_features(((2, 15),), 15, ((2, 17),))[0][4] == 5  # fret 17 is 5 above HIGH_FROM
# an extra per-shape cost (the NN's opinion) can override the effort costs: force the open G string
assert best_path([single([(3, 0), (2, 5)]), single([(3, 2), (2, 7)])],
                 lambda k, sh: 0 if sh[0][0] == 3 else 50) == [((3, 0),), ((3, 2),)]


def group_notes(notes):
    """(start_s, midi) notes, time-sorted -> DP steps: lists of indices into `notes` played together.
    Notes starting within CHORD_WINDOW form one step; unplayable notes are dropped."""
    groups = []
    for i, (t, m) in enumerate(notes):
        if not positions(m):
            continue  # unplayable (e.g. an overtone above the top fret)
        if groups and t - notes[groups[-1][0]][0] <= CHORD_WINDOW:
            groups[-1].append(i)
        else:
            groups.append([i])
    steps = []
    for g in groups:
        while g and not shapes([notes[i][1] for i in g]):
            g = playable_part(notes, g)
        if g:
            steps.append(g)
    return steps


def playable_part(notes, g):
    """A chord with no holdable shape (often one misheard note, like an A3 inside a G chord): drop the one note
    whose removal leaves the easiest shape (lowest top fret; ties: a note doubled elsewhere in the chord). The dropped note gets no spot. If no single drop
    works, drop the last note and try again."""
    best = None
    for k in range(len(g)):
        rest = g[:k] + g[k + 1:]
        options = shapes([notes[i][1] for i in rest])
        if options:
            top = min(max(f for _, f in sh) for sh in options)
            unique = notes[g[k]][1] % 12 not in {notes[i][1] % 12 for i in rest}  # tie: drop a doubled note first
            if best is None or (top, unique) < best[0]:
                best = ((top, unique), rest)
    return best[1] if best else g[:-1]


assert group_notes([(0, 43), (0, 50), (0, 55), (0, 57), (0, 59), (0, 67)]) == [[0, 1, 3, 4, 5]]  # drops the doubled G3 -> 3-x-0-2-0-3


def hint_applies(hint, t, t0):
    """hint = (fret, seconds): the player said "my hand was around this fret" for the first `seconds` of the clip
    (None = the whole clip)."""
    return hint is not None and (hint[1] is None or t - t0 <= hint[1])


def assign(notes, probs=None, hint=None):
    """(start_s, midi) notes, time-sorted -> groups of [(midi, (string, fret)), ...], chords as one hand shape.
    probs: optional NN string probabilities per note; then picking an unlikely string costs W_NN * -log(p).
    hint: optional (fret, seconds or None) from the player; a fretted shape costs W_HINT * |lowest fret - hint|
    while the hint applies (same form as the video hint in tools/kenneth_video.py). Open strings are free."""
    steps = group_notes(notes)

    def extra(k, shape):
        c = 0.0
        if probs is not None:
            c += W_NN * sum(-math.log(probs[i][s] + 1e-6) for i, (s, _) in zip(steps[k], shape))
        fretted = [f for _, f in shape if f > 0]
        if fretted and notes and hint_applies(hint, notes[steps[k][0]][0], notes[0][0]):
            c += (W_HINT if hint[1] is not None else W_HINT / 2) * abs(min(fretted) - hint[0])
        return c
    path = best_path([shapes([notes[i][1] for i in g]) for g in steps], extra)
    return [[(notes[i][1], spot) for i, spot in zip(g, shape)] for g, shape in zip(steps, path)]


LEGATO_GAP = 0.25  # a hammer-on / pull-off follows the picked note within this many seconds


def legato_like(a, b):
    """Could note b (start_s, midi) be hammered on / pulled off from note a? Quick and a small step (1-4 semitones)."""
    return CHORD_WINDOW < b[0] - a[0] <= LEGATO_GAP and 1 <= abs(b[1] - a[1]) <= 4


def legato(notes, spots):
    """{i: "h" or "p"}: note i is hammered on (up) / pulled off (down) from note i-1: both single notes (no chord
    around them), quick small step, same string. Real players do this all the time in fingerstyle; written as
    3h5 / 5p3, and the second note isn't picked (no pick attack, cuts the first note off)."""
    def alone(i):
        return all(abs(notes[j][0] - notes[i][0]) > CHORD_WINDOW for j in (i - 1, i + 1) if 0 <= j < len(notes))
    out = {}
    for i in range(1, len(notes)):
        a, b = spots[i - 1], spots[i]
        if a and b and a[0] == b[0] and legato_like(notes[i - 1], notes[i]) and alone(i - 1) and alone(i):
            out[i] = "h" if b[1] > a[1] else "p"
    return out


assert legato([(0, 57), (0.15, 59), (0.3, 57), (1, 60)], [(3, 2), (3, 4), (3, 2), (4, 1)]) == {1: "h", 2: "p"}
assert legato([(0, 57), (0.15, 59)], [(3, 2), (4, 0)]) == {}  # different strings: picked


DROP_UNFIT = True  # quiet notes that don't fit their chord are dropped (see assign_two_pass)


def assign_two_pass(notes, amps, strong_velocity, probs=None, hint=None):
    """Like assign, but quiet notes (velocity < strong_velocity) can't steer the hand: the DP plans the path on
    the confident notes only, then each quiet note goes on the spot closest to where the hand is at that moment.
    Protects against a few ghost notes dragging the whole song somewhere else. -> one (string, fret) per note."""
    strong = [i for i, a in enumerate(amps) if round(127 * a) >= strong_velocity]
    spot = {}
    if strong:
        sub = [notes[i] for i in strong]
        sub_probs = [probs[i] for i in strong] if probs is not None else None
        for g, group in zip(group_notes(sub), assign(sub, sub_probs, hint)):
            for k, (_, s) in zip(g, group):
                spot[strong[k]] = s
    times = [notes[i][0] for i in strong]
    for i, (t, m) in enumerate(notes):
        if i in spot or not positions(m):
            continue
        frets = [spot[strong[k]][1] for k in range(len(strong)) if strong[k] in spot and abs(times[k] - t) <= 1.0 and spot[strong[k]][1] > 0]
        here = sum(frets) / len(frets) if frets else 0  # the hand's rough position around this note
        if not frets and hint_applies(hint, t, notes[0][0]):
            here = hint[0]
        # a quiet note inside a chord must fit the chord: a free string, and the whole shape still holdable
        chord = [spot[k] for k in spot if abs(notes[k][0] - t) <= CHORD_WINDOW]
        fits = [p for p in positions(m) if p[0] not in {s for s, _ in chord} and fingers_ok(tuple(chord) + (p,))
                and max([f for _, f in chord + [p] if f] or [0]) - min([f for _, f in chord + [p] if f] or [0]) <= MAX_SPAN]
        if not fits and DROP_UNFIT:
            continue  # quiet and can't be played with the chord: most likely a ghost note
        spot[i] = min(fits or positions(m), key=lambda p: (abs(p[1] - here) if p[1] else abs(here - 0) * 0.5, p[1]))
    return [spot.get(i) for i in range(len(notes))]


assert assign([(0, 55)]) == [[(55, (3, 0))]]  # a lone G3: open G, not fret 15 on the low E
assert assign_two_pass([(0, 55), (0.5, 57)], [0.9, 0.1], 60) == [(3, 0), (3, 2)]
# a quiet A3 that would make this G chord unholdable (frets 3-5-7 + 3 on the high e) is dropped
assert assign_two_pass([(0, 43), (0, 50), (0, 55), (0, 57), (0, 59), (0, 67)], [.8, .3, .8, .3, .8, .8], 55)[3] is None
# a hint moves an ambiguous phrase: E4-F#4-G4 sits by the nut by default, up at frets 11-12 with hint 12
assert [sp for g in assign([(0, 64), (0.5, 66), (1, 67)], hint=(12, None)) for _, sp in g] == [(5, 0), (3, 11), (3, 12)]


def render(columns):
    """List of columns, each a list of (string, fret) played together -> 6-line ASCII tab."""
    lines = []
    for string in range(5, -1, -1):  # high e on top, like real tab
        row = ""
        for col in columns:
            width = max(len(str(f)) for _, f in col)
            fret = next((f for s, f in col if s == string), None)
            row += (str(fret).rjust(width, "-") if fret is not None else "-" * width) + "-"
        lines.append("eBGDAE"[5 - string] + "|-" + row + "|")
    return "\n".join(lines)


assert seconds("30s") == 30 and seconds("1:05") == 65


def make_tab(source, start=0, length=None, listener="basic-pitch", separate=False, timbre=False, nn=False, capo=0,
             hint=None):
    """YouTube URL / audio file / Basic Pitch .csv -> (notes as (start_s, midi), one (string, fret) per note).
    capo: a capo at fret N = a guitar tuned N semitones up, so notes are shifted down N and frets come out
    relative to the capo, like a capo tab. Returned midis are shifted too (notes below the capo get no spot).
    hint: (fret, seconds or None), where the player says their hand was (capo-relative), see assign()."""
    wav = None
    if source.endswith(".csv"):
        with_amp = load_notes(source, with_amp=True)
    else:
        wav = get_audio(source, start, length)
        if separate:
            wav = separate_guitar(wav)
        with_amp = (transcribe_ymt3 if listener == "ymt3" else transcribe)(wav, with_amp=True)
    notes = [(t, m) for t, m, _ in with_amp]

    probs = None
    # shortcut: timbre is opt-in. +10 points on GuitarSet's guitar, +2 on a new guitar (Guitar-TECHS), but it made
    # our 2 YouTube clips worse (it learned one guitar). Make it default once trained on many guitars (GOAT etc.).
    if wav and timbre:  # model trained by `python timbre.py save`
        import timbre as timbre_model
        probs = timbre_model.audio_probs(timbre_model.load_model(), wav, notes)
    # shortcut: NN is opt-in; on our 2 real YouTube clips it did worse than hand-built costs despite +3% on
    # GuitarSet labels. Make it the default once it wins on Basic Pitch output of real audio.
    if nn:  # model trained by `python neural.py save`
        from neural import load_model, string_probs
        nn_probs = string_probs(load_model(), notes)
        probs = nn_probs if probs is None else [[a * b / max(1e-9, sum(x * y for x, y in zip(p, q))) for a, b in zip(p, q)]
                                                for p, q in zip(probs, nn_probs)]
    # shortcut: timbre/NN probs come from the real pitches; with a capo the strings sound a bit different
    notes = [(t, m - capo) for t, m in notes]
    spots = assign_two_pass(notes, [a for *_, a in with_amp], STRONG_VELOCITY, probs, hint)
    return notes, spots


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Audio -> guitar tab.")
    ap.add_argument("source", help="YouTube URL, audio file, or Basic Pitch note-events .csv")
    ap.add_argument("--start", type=seconds, default=0, help="where to start, e.g. 0:07 or 7 (skip a talking intro)")
    ap.add_argument("--end", type=seconds, help="where to stop, e.g. 0:22")
    ap.add_argument("--length", type=seconds, help="how long to transcribe instead of --end (default: to the end)")
    ap.add_argument("--nn", action="store_true", help="add the trained NN's string opinions to the DP (experimental)")
    ap.add_argument("--listener", choices=("basic-pitch", "ymt3"), default="basic-pitch",
                    help="which model hears the notes (ymt3 = YourMT3+, needs third_party/ setup, slower)")
    ap.add_argument("--best", action="store_true",
                    help="try to match where the original player played (YourMT3+ listener + timbre; slower). "
                         "Without it you get the easiest playable positions.")
    ap.add_argument("--separate", action="store_true", help="isolate the guitar from a band recording first (Demucs)")
    ap.add_argument("--timbre", action="store_true", help="also use the sound of each note to guess its string (experimental)")
    ap.add_argument("--capo", type=int, default=0, help="capo fret: frets are written relative to it (0 = no capo)")
    args = ap.parse_args()
    if args.end is not None:
        args.length = args.end - args.start
        assert args.length > 0, "--end must be after --start"
    if args.best:  # 73.7% end-to-end on GuitarSet's unseen progression vs 52.1% for the default (journal)
        args.listener, args.timbre = "ymt3", True

    notes, spots = make_tab(args.source, args.start, args.length, args.listener, args.separate, args.timbre, args.nn, args.capo)
    columns = [[spots[i] for i in g] for g in group_notes(notes)]
    for i in range(0, len(columns), 32):  # 32 columns per line so it fits the terminal
        print(render(columns[i:i + 32]) + "\n")
