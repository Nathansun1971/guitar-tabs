"""Why did the Percussive hits switch miss a slap? Lists every percussive spike in a clip and the rule that kept or
dropped it (too weak, off the beat, a note starts there), using the same steps as the web app (Best listener).
    .venv/bin/python tools/hit_check.py audio/uploads/XXXX.wav [more.wav ...]
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import percussion as P
import tab
from web.server import find_beats

for wav in sys.argv[1:]:
    notes, _ = tab.make_tab(wav, listener="ymt3", timbre=True)
    beats, _ = find_beats(wav)
    kept = 0
    print(f"\n{os.path.basename(wav)}: {len(notes)} notes, {len(beats)} beats")
    print(f"{'time':>6} {'strength':>8} {'perc/harm':>9} {'to beat':>7} {'notes':>5}  verdict")
    for t, strength, ratio in P.spikes(wav):
        gap = min((abs(b - t) for b in beats), default=0)
        close = [tab.note_name(n[1]) if hasattr(tab, "note_name") else n[1] for n in notes if abs(n[0] - t) < P.NEAR]
        near = len(close)
        if strength < P.MIN_STRENGTH or ratio < P.MIN_RATIO:
            why = "dropped: too weak"
        elif beats and gap > P.ON_BEAT:
            why = "dropped: off the beat"
        elif near and ratio < P.FAKE_NOTE_RATIO:
            why = "dropped: a note starts there"
        else:
            why = "HIT" + (" (replaces a fake note)" if near else "")
            kept += 1
        print(f"{t:6.2f} {strength:8.1f} {ratio:9.2f} {gap:7.2f} {near:5}  {why:28} {' '.join(map(str, close))}")
    print(f"kept {kept}")
    hits, fake = P.find_hits(wav, notes, beats=beats)  # the real rule, as the app runs it
    print("app finds hits at:", " ".join(f"{h:.2f}" for h in hits), f"| fake notes removed: {len(fake)}")
