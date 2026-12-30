"""Is our tab playable? For one audio file: chords no hand can hold, and fast big jumps (>5 frets in <0.4 s).
Usage: python tools/playable_check.py audio/input/SONG.wav   (runs Best: YourMT3+ + timbre)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tab
f = sys.argv[1]
notes, spots = tab.make_tab(f, listener="ymt3", timbre=True)
# group into columns of notes sounding together
cols, cur = [], []
for (t, m), sp in zip(notes, spots):
    if sp is None: continue
    if cur and t - cur[0][0] > tab.CHORD_WINDOW: cols.append(cur); cur = []
    cur.append((t, m, sp))
cols.append(cur)
bad_shape, jumps = 0, []
prev_t, prev_lo, prev_hi = None, None, None
for c in cols:
    sh = tuple(sp for _, _, sp in c)
    if not tab.fingers_ok(sh) or len({s for s, _ in sh}) < len(sh):
        bad_shape += 1; print("UNHOLDABLE", round(c[0][0], 2), sh)
    fr = [f for _, f in sh if f]
    if fr:
        lo, hi = min(fr), max(fr)
        if prev_lo is not None and c[0][0] - prev_t < 0.4 and (lo - prev_hi > 5 or prev_lo - hi > 5):
            jumps.append((round(prev_t, 2), round(c[0][0], 2), (prev_lo, prev_hi), (lo, hi), [m for _, m, _ in c]))
        prev_t, prev_lo, prev_hi = c[0][0], lo, hi
print(len(cols), "columns,", bad_shape, "unholdable,", len(jumps), "fast big jumps (>5 frets in <0.4 s)")
for j in jumps: print("  JUMP", j)
