"""python viz.py -> viz.html: where the fretting hand goes, naive vs DP (vs a real tab), for each test clip."""
import html
from tab import load_notes, positions, pick_lowest, assign, path_cost, note_name, render

STRING_NAMES = "E A D G B e".split()
SCOM_RIFF = [62, 74, 69, 67, 79, 69, 78, 69] * 2
SCOM_HUMAN = [(2, 12), (4, 15), (3, 14), (3, 12), (5, 15), (3, 14), (5, 14), (3, 14)] * 2

# (title, (start_s, midi) notes, real human tab or None)
CASES = [
    ("Happy Birthday (real audio)", load_notes("audio/output/clip_basic_pitch.csv"), None),
    ("Sweet Child O' Mine riff (clean, typed in)", [(i * 0.25, m) for i, m in enumerate(SCOM_RIFF)], SCOM_HUMAN),
    ("Sweet Child O' Mine riff (real audio)", load_notes("audio/output/scom/clip_basic_pitch.csv"), None),
]
METHODS = [("Naive: lowest fret", "--naive"), ("DP: least effort", "--dp"), ("Real tab", "--human")]


def hand_travel(path):
    """Frets the hand slides in total. Open strings don't move the hand, so skip them."""
    frets = [f for _, f in path if f > 0]
    return sum(abs(b - a) for a, b in zip(frets, frets[1:]))


def panel(midis, options, path, color_var, label):
    step, top, h, left = 16, 14, 150, 34
    y = lambda fret: top + h - fret * h / 20
    w = left + step * len(path) + 10
    out = [f'<svg width="{w}" height="{top + h + 22}" role="img" aria-label="{html.escape(label)}">']
    for fret in (0, 5, 10, 15, 20):  # recessive grid
        out.append(f'<line x1="{left}" x2="{w}" y1="{y(fret)}" y2="{y(fret)}" class="grid"/>'
                   f'<text x="{left - 6}" y="{y(fret) + 4}" class="axis" text-anchor="end">{fret}</text>')
    for i, opts in enumerate(options):  # every possible spot = the DP's grid
        for _, fret in opts:
            out.append(f'<circle cx="{left + 8 + i * step}" cy="{y(fret)}" r="2.5" class="option"/>')
    pts = " ".join(f"{left + 8 + i * step},{y(f)}" for i, (_, f) in enumerate(path))
    out.append(f'<polyline points="{pts}" fill="none" stroke="var({color_var})" stroke-width="2"/>')
    for i, ((s, f), m) in enumerate(zip(path, midis)):
        tip = f"note {i + 1}: {note_name(m)} → {STRING_NAMES[s]} string, {'open' if f == 0 else f'fret {f}'}"
        out.append(f'<circle cx="{left + 8 + i * step}" cy="{y(f)}" r="4.5" fill="var({color_var})" class="pick">'
                   f'<title>{html.escape(tip)}</title></circle>')
    out.append("</svg>")
    return "".join(out)


def section(title, notes, human):
    dp = [pair for group in assign(notes) for pair in group]  # chords are flattened to one dot per note
    midis = [m for m, _ in dp]
    options = [positions(m) for m in midis]
    paths = {"--naive": [pick_lowest(o) for o in options], "--dp": [spot for _, spot in dp], "--human": human}
    rows = []
    for label, var in METHODS:
        path = paths[var]
        if path is None:
            continue
        cost = path_cost([(spot,) for spot in path])
        rows.append(
            f'<div class="row"><div class="meta"><span class="swatch" style="background:var({var})"></span>'
            f'<b>{label}</b><br><span class="num">{hand_travel(path)}</span> frets moved'
            f'<br><span class="sub">cost score {cost:.1f}</span></div>'
            f'<div class="plot">{panel(midis, options, path, var, f"{title}: {label}")}'
            f'<details><summary>tab</summary><pre>{html.escape(render([[spot] for spot in path]))}</pre></details></div></div>')
    return f"<section><h2>{html.escape(title)}</h2><p class='sub'>{len(midis)} notes</p>{''.join(rows)}</section>"


PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Fret path viewer</title><style>
.viz-root {{ color-scheme: light; --surface-1:#fff; --text-primary:#191919; --text-secondary:#666; --grid:#e6e6e6;
  --naive:#257de0; --dp:#f47230; --human:#00b894; }}
@media (prefers-color-scheme: dark) {{ .viz-root {{ color-scheme: dark; --surface-1:#191919; --text-primary:#efefef;
  --text-secondary:#9c9c9c; --grid:#333; --naive:#338ced; --dp:#e76624; --human:#00a888; }} }}
body {{ margin:0; }}
.viz-root {{ background:var(--surface-1); color:var(--text-primary); font:14px/1.4 -apple-system, system-ui, sans-serif;
  padding:24px 32px; min-height:100vh; }}
h1 {{ font-size:20px; margin:0 0 4px; }} h2 {{ font-size:16px; margin:32px 0 0; }}
.sub, .axis {{ color:var(--text-secondary); fill:var(--text-secondary); font-size:12px; }}
.row {{ display:flex; gap:16px; align-items:flex-start; margin-top:12px; }}
.meta {{ width:170px; flex:none; }} .num {{ font-size:22px; font-weight:600; }}
.swatch {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:6px; }}
.plot {{ overflow-x:auto; }} .grid {{ stroke:var(--grid); stroke-width:1; }}
.option {{ fill:var(--text-secondary); opacity:.35; }} .pick {{ stroke:var(--surface-1); stroke-width:2; }}
pre {{ font-size:12px; }} summary {{ cursor:pointer; color:var(--text-secondary); font-size:12px; }}
</style></head><body><div class="viz-root">
<h1>Where does the fretting hand go?</h1>
<p class="sub">Each dot is a note: higher = further up the neck. Gray dots are every spot that note <i>could</i> be played
(the DP's options grid). The line is the path the hand takes, so a flat line is good and spikes are hand jumps.
Hover a dot for the note and string.</p>
{body}</div></body></html>"""

if __name__ == "__main__":
    with open("viz.html", "w") as f:
        f.write(PAGE.format(body="".join(section(*c) for c in CASES)))
    print("wrote viz.html")
