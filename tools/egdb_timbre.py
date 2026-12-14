"""Does training timbre on EGDB (electric guitar, several amp tones) help on unseen electric audio?
Train: (A) GuitarSet + Guitar-TECHS P1-P2 (the saved model's recipe) vs (B) A + EGDB clips 1-215 (DI + Marshall).
Test: EGDB clips 216-240 through the JCjazz amp (new clips, new amp) and Guitar-TECHS P3 music (new guitar).
Scores: string+fret accuracy on the true notes, DP vs DP x timbre.
  .venv/bin/python tools/egdb_timbre.py [mesa] [degraded]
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

EGDB = timbre.EGDB
TEST_CLIPS = timbre.EGDB_TEST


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
    labels = {c: timbre.load_egdb(c) for c in clips}
    clips = [c for c in clips if labels[c]]
    print(f"{len(labels)} EGDB clips, {len(clips)} with certain string labels")
    gs = [timbre.recording_features(f) for f in sorted(glob.glob("data/guitarset/0[0-4]_*.jams")) if load_truth(f)]
    base = gs + timbre.techs_features()
    def egdb_train(amps):
        return [timbre.file_features(f"{EGDB}/audio_{amp}/{c}.wav", labels[c]) for c in clips if c not in TEST_CLIPS
                for amp in amps if os.path.exists(f"{EGDB}/audio_{amp}/{c}.wav")]
    tests = {
        "EGDB 216-240, JCjazz amp": [(f"{EGDB}/audio_JCjazz/{c}.wav", labels[c]) for c in clips
                                     if c in TEST_CLIPS and os.path.exists(f"{EGDB}/audio_JCjazz/{c}.wav")],
        "EGDB 216-240, Plexi amp": [(f"{EGDB}/audio_Plexi/{c}.wav", labels[c]) for c in clips
                                    if c in TEST_CLIPS and os.path.exists(f"{EGDB}/audio_Plexi/{c}.wav")],
        "Guitar-TECHS P3 music": [(f.replace("/midi/midi_", "/audio/micamp/micamp_").replace(".mid", ".wav"), load_techs(f))
                                  for f in sorted(glob.glob(TECHS_DIR + "/midi/*.mid"))],
    }
    models = {"no timbre": None}
    torch.manual_seed(0)
    models["timbre: GuitarSet + TECHS"] = timbre.train(base)
    torch.manual_seed(0)
    models["timbre: + EGDB DI, Marshall"] = timbre.train(base + egdb_train(("DI", "Marshall")))
    if "degraded" in sys.argv:  # + YouTube-like degraded GuitarSet copies
        torch.manual_seed(0)
        deg = timbre.degraded_features(sorted(glob.glob("data/guitarset/0[0-4]_*.jams")))
        models["timbre: + EGDB 3 tones + degraded"] = timbre.train(base + egdb_train(("DI", "Marshall", "Mesa")) + deg)
    if "mesa" in sys.argv:  # add the high-gain Mesa tone too (and Ftwin: all 4 of EGDB's training tones)
        torch.manual_seed(0)
        models["timbre: + EGDB DI, Marshall, Mesa"] = timbre.train(base + egdb_train(("DI", "Marshall", "Mesa")))
        torch.manual_seed(0)
        models["timbre: + EGDB all 4 tones"] = timbre.train(base + egdb_train(("DI", "Marshall", "Mesa", "Ftwin")))
    for tname, items in tests.items():
        for mname, tm in models.items():
            print(f"{tname:26} {mname:34} {accuracy(tm, items):.1%}", flush=True)
