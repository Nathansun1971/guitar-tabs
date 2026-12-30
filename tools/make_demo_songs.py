"""Build the demo website's songs: real recordings, our tab, and what the player really did (web/demo/songs/).

    .venv/bin/python tools/make_demo_songs.py

The recordings come from GuitarSet (CC BY 4.0, see web/demo/songs/CREDITS.md). A pickup on every string logged the
true string and fret, so the page can show the player's hand next to ours and color every note.

It has to be a fair test, so nothing here was trained on these songs: YourMT3+ never saw chord progression 3, and the
string model is trained again without this player and without progression 3 (the saved models/timbre.pt saw both).
The strings it chose are kept in strings.json, one digit per note, so the page can be rebuilt without that data.
"""
import csv
import glob
import json
import os
import re
import statistics
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import chords
import layers
import notation
import rhythm
import tab
from eval import load_truth

OUT = os.path.join(ROOT, "web/demo/songs")
SONGS = {"jazz": ("01_Jazz3-150-C_solo", "Fast jazz solo"),
         "funk": ("00_Funk3-112-C#_solo", "Funk solo"),
         "ballad": ("01_SS3-84-Bb_comp", "Slow ballad")}


def heard(name):
    """The notes YourMT3+ heard (cached by audio_eval.py), cleaned like tab.transcribe_ymt3 does."""
    with open(f"data/guitarset/ymt3/{name}_mic.csv") as f:
        return tab.drop_unison_repeats(sorted((float(t), int(m)) for t, m, prog in csv.reader(f)
                                              if tab.positions(int(m)) and 24 <= int(prog) <= 31))


def held_out_strings(name, notes):
    """Pick strings with a timbre model that never heard this player or chord progression 3. -> "3322x4..." """
    import timbre
    train = [f for f in glob.glob("data/guitarset/*.jams")
             if os.path.basename(f)[:2] not in (name[:2], timbre.TEST_PLAYER) and not re.search(r"_[A-Za-z]+3-", f)]
    model = timbre.train([timbre.recording_features(f) for f in sorted(train)])
    probs = timbre.audio_probs(model, f"data/guitarset/mic/{name}_mic.wav", notes)
    spots = tab.assign_two_pass(notes, [1.0] * len(notes), tab.STRONG_VELOCITY, probs)
    return "".join(str(sp[0]) if sp else "x" for sp in spots)


def compare(truth, notes, spots):
    """Match our notes to the player's (same pitch, within 50 ms). -> ({note index: label}, notes heard, notes right)"""
    labels, right, taken = {i: {"status": "extra"} for i, sp in enumerate(spots) if sp}, 0, set()
    for t, m, spot in truth:
        near = [(abs(t - a), j) for j, (a, b) in enumerate(notes) if b == m and abs(a - t) <= .05 and j not in taken]
        if near:
            j = min(near)[1]
            taken.add(j)
            if spots[j]:
                same = tuple(spots[j]) == tuple(spot)
                right += same
                labels[j] = {"status": "right" if same else "wrong", "expected": spot}
    return labels, len(taken), right


def build(key, strings):
    name, title = SONGS[key]
    notes = heard(name)
    spots = [None if c == "x" else (int(c), m - tab.OPEN_STRINGS[int(c)]) for c, (_, m) in zip(strings, notes, strict=True)]
    found = json.load(open(f"data/guitarset/beats/{name}_mic.json"))
    beats, down = rhythm.fold_tempo(found["beats"], found["downbeats"]), found["downbeats"]

    # from here on: the same steps as web/server.py
    groups = tab.group_notes(notes)
    pos, used, _ = rhythm.quantize([notes[g[0]][0] for g in groups], beats)
    at = {k: p for g, p in zip(groups, pos) for k in g}
    seconds = lambda p: round(rhythm.to_seconds([p], used)[0], 3)
    bpm = round(60 / statistics.median([b - a for a, b in zip(beats, beats[1:])]))
    leg, layer = tab.legato(notes, spots), layers.split_layers(notes)
    way = layers.strum_directions(notes, spots, layer)
    # a solo has no chords of its own: names guessed from a single-note line are mostly noise, so leave them out
    named = [] if name.endswith("_solo") else chords.name_chords(
        [(at[i], m) for i, (_, m) in enumerate(notes) if spots[i]], notation.bars_from(int(max(pos)) + 1, used, down))
    tex = notation.alphatex([(at[i], *sp, *(("h",) if i + 1 in leg else ())) for i, sp in enumerate(spots) if sp],
                            used, down, bpm, 0, title=title, chords=dict(named), strums={at[i]: w for i, w in way.items()})
    truth = load_truth(f"data/guitarset/{name}.jams")
    labels, n_heard, right = compare(truth, notes, spots)
    columns = [[spots[i] for i in g if spots[i]] for g in groups]
    body = {"id": key, "example": True, "title": title, "audio": f"songs/{key}.m4a", "video": None, "capo": 0,
            "about": f"{right / len(truth):.0%} of the player's {len(truth)} notes on the exact same string and fret",
            "quality": "best", "full_song": False, "bpm": bpm,
            "notes": [{"i": i, "t": round(t, 3), "midi": m, "string": sp[0], "fret": sp[1], "layer": layer[i],
                       "legato": leg.get(i), "dir": way.get(i), "pos": str(at[i]), "ts": seconds(at[i])}
                      for i, ((t, m), sp) in enumerate(zip(notes, spots)) if sp],
            "text": "\n\n".join(tab.render(columns[k:k + 32]) for k in range(0, len(columns), 32)),
            "beats": beats, "downbeats": down, "beats_used": [round(b, 4) for b in used],
            "alphatex": tex, "texes": {"both": tex},
            "chords": [{"pos": str(p), "ts": seconds(p), "name": n} for p, n in named],
            "labels": labels,
            "real": [{"i": i, "t": round(t, 3), "string": s, "fret": f} for i, (t, _, (s, f)) in enumerate(truth)]}
    with open(f"{OUT}/{key}.json", "w") as f:
        json.dump(body, f, separators=(",", ":"))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"data/guitarset/mic/{name}_mic.wav", "-af", "loudnorm=I=-16:TP=-1.5",
                    "-ar", "44100", "-b:a", "96k", "-movflags", "+faststart", f"{OUT}/{key}.m4a"], check=True)
    print(f"{key}: {len(truth)} real notes, {n_heard} heard, {right} on the same spot, {len(notes) - n_heard} extra, {bpm} BPM")


def main():
    saved = f"{OUT}/strings.json"
    strings = json.load(open(saved)) if os.path.exists(saved) else {}
    for key, (name, _) in SONGS.items():
        if name not in strings:
            strings[name] = held_out_strings(name, heard(name))
        build(key, strings[name])
    with open(saved, "w") as f:
        json.dump(strings, f, indent=1)


if __name__ == "__main__":
    main()
