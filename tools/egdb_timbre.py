"""Does training timbre on EGDB (electric guitar, several amp tones) help on unseen electric audio?
Train: (A) GuitarSet + Guitar-TECHS P1-P2 (the saved model's recipe) vs (B) A + EGDB clips 1-215 (DI + Marshall).
Test: EGDB clips 216-240 through the JCjazz amp (new clips, new amp) and Guitar-TECHS P3 music (new guitar).
Scores: string+fret accuracy on the true notes, DP vs DP x timbre.
  .venv/bin/python tools/egdb_timbre.py
"""
import glob
import itertools
import os
import sys
import numpy as np
import pretty_midi
import soundfile as sf
import torch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tab
import timbre
from audio_eval import TECHS_DIR, load_techs
from eval import load_truth

EGDB = "data/egdb"
TEST_CLIPS = range(216, 241)  # EGDB's own clip split (README: 216-241 for testing)


def load_egdb(clip):
    """EGDB label -> time-sorted (start_s, midi, (string, fret)), or None when the string labels aren't certain.
    One MIDI track per string, high e first, but strings with no notes are left out, and some files name their
    tracks "1".."6" (string number) while others leave them blank. Keep a clip only if its tracks are named, or
    exactly one in-order string mapping puts every note on a playable fret.
    # shortcut: some EGDB labels are wrong (e.g. clip 101's G track has pitch 52); we drop those clips, not fix them"""
    ins = pretty_midi.PrettyMIDI(f"{EGDB}/audio_label/{clip}.midi").instruments
    fits = lambda inst, s: all(0 <= n.pitch - tab.OPEN_STRINGS[s] <= tab.MAX_FRET for n in inst.notes)
    if ins and all(i.name in ("1", "2", "3", "4", "5", "6") for i in ins):
        strings = [6 - int(i.name) for i in ins]  # name 1 = high e = our string 5
        if not all(fits(i, s) for i, s in zip(ins, strings)):
            return None
    else:
        ok = [c for c in itertools.combinations(range(6), len(ins)) if all(fits(i, 5 - k) for i, k in zip(ins, c))]
        if len(ok) != 1:
            return None
        strings = [5 - k for k in ok[0]]
    return sorted((n.start, n.pitch, (s, n.pitch - tab.OPEN_STRINGS[s])) for i, s in zip(ins, strings) for n in i.notes)


def feats(wav, truth):
    audio, sr = sf.read(wav, dtype="float32", always_2d=True)
    audio = audio.mean(1)
    x = torch.from_numpy(np.stack([timbre.harmonic_features(audio, sr, t, m) for t, m, _ in truth]))
    mask = torch.tensor([[0 <= m - o <= tab.MAX_FRET for o in tab.OPEN_STRINGS] for _, m, _ in truth])
    return x, mask, torch.tensor([s for _, _, (s, _) in truth])


def accuracy(tm, items):
    """items: (wav, truth). DP x timbre (or plain DP when tm is None) on the true notes."""
    ok = n = 0
    for wav, truth in items:
        notes = [(t, m) for t, m, _ in truth]
        pr = timbre.audio_probs(tm, wav, notes) if tm else None
        spots = [s for g in tab.assign(notes, pr) for _, s in g]
        ok += sum(p == h for p, (_, _, h) in zip(spots, truth))
        n += len(truth)
    return ok / n


if __name__ == "__main__":
    clips = sorted(int(os.path.basename(f).split(".")[0]) for f in glob.glob(f"{EGDB}/audio_label/*.midi"))
    labels = {c: load_egdb(c) for c in clips}
    clips = [c for c in clips if labels[c]]
    print(f"{len(labels)} EGDB clips, {len(clips)} with certain string labels")
    gs = [timbre.recording_features(f) for f in sorted(glob.glob("data/guitarset/0[0-4]_*.jams")) if load_truth(f)]
    base = gs + timbre.techs_features()
    egdb_train = []
    for c in clips:
        if c in TEST_CLIPS:
            continue
        truth = labels[c]
        for amp in ("DI", "Marshall"):
            wav = f"{EGDB}/audio_{amp}/{c}.wav"
            if truth and os.path.exists(wav):
                egdb_train.append(feats(wav, truth))
    print(f"EGDB training recordings: {len(egdb_train)} ({sum(len(x[2]) for x in egdb_train)} notes)", flush=True)
    tests = {
        "EGDB 216-240, JCjazz amp": [(f"{EGDB}/audio_JCjazz/{c}.wav", labels[c]) for c in clips
                                     if c in TEST_CLIPS and os.path.exists(f"{EGDB}/audio_JCjazz/{c}.wav")],
        "Guitar-TECHS P3 music": [(f.replace("/midi/midi_", "/audio/micamp/micamp_").replace(".mid", ".wav"), load_techs(f))
                                  for f in sorted(glob.glob(TECHS_DIR + "/midi/*.mid"))],
    }
    models = {"no timbre": None}
    torch.manual_seed(0)
    models["timbre: GuitarSet + TECHS"] = timbre.train(base)
    torch.manual_seed(0)
    models["timbre: + EGDB"] = timbre.train(base + egdb_train)
    for tname, items in tests.items():
        for mname, tm in models.items():
            print(f"{tname:26} {mname:28} {accuracy(tm, items):.1%}", flush=True)
