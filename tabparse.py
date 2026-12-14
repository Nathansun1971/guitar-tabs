"""Read a text tab (Ultimate Guitar style) -> list of columns, each a list of (string, fret) played together.

    e|-----0---|        string 5 = high e (top line), string 0 = low E (bottom line), like tab.py
    B|---1---1-|        each number = a fret; numbers in the same column = a chord
    G|-2-------|        left to right = order in time (spacing says nothing about seconds)

python tabparse.py song.txt   -> prints what it read, re-drawn by tab.py's render()
"""
import re
import sys

LINE = re.compile(r"^\s*([eBGDAEbgda])?\s*[|:]?(.*[-–].*)$")  # optional string name, then a line with dashes
NAMES = "EADGBe"  # index = our string number


def _blocks(text):
    """Text -> list of 6-line blocks (top line first). Lyrics, chord names, blank lines are skipped."""
    blocks, run = [], []
    for raw in text.splitlines() + [""]:
        m = LINE.match(raw.rstrip())
        if m and (raw.count("-") >= 3 or "|" in raw):  # "|" lets a tiny block like B|-10-| count
            run.append(m)
            continue
        # shortcut: only standard 6-string blocks; 7-string or bass tabs (4 lines) are ignored
        if len(run) == 6:
            blocks.append(run)
        run = []
    return blocks


def _string_of(block):
    """Which string each of the 6 lines is: top = high e, unless the labels say low E is on top (E A D G B e)."""
    labels = "".join(m.group(1) or "?" for m in block)
    if labels == "EADGBe":  # flipped tab, low string first
        return [0, 1, 2, 3, 4, 5]
    return [5, 4, 3, 2, 1, 0]


def parse(text):
    """Tab text -> [[(string, fret), ...], ...] one entry per column, in playing order."""
    columns = []
    for block in _blocks(text):
        strings = _string_of(block)
        events = []  # (start_col, end_col, string, fret)
        for line_no, m in enumerate(block):
            body = m.group(2)
            for num in re.finditer(r"\d+", body):
                fret = int(num.group())
                if num.start() > 0 and body[num.start() - 1] in "br":  # 12b14 = ONE note bent up to 14's pitch
                    continue
                if fret > 24:  # shortcut: two notes written with no dash between ("123") can't be split; skip
                    continue
                events.append((num.start(), num.end(), strings[line_no], fret))
        events.sort()
        # a 2-digit fret over a 1-digit one ("12" above "-9") is still one chord: group overlapping spans
        group, end = [], -1
        for s, e, string, fret in events:
            if group and s >= end:
                columns.append(_dedupe(group))
                group = []
            group.append((string, fret))
            end = max(end, e) if len(group) > 1 else e
        if group:
            columns.append(_dedupe(group))
    return columns


def _dedupe(group):
    """One note per string in a column (a sloppy tab can put two numbers on one string): keep the first."""
    seen, out = set(), []
    for string, fret in group:
        if string not in seen:
            seen.add(string)
            out.append((string, fret))
    return sorted(out)


def capo_of(text):
    """'Capo: Fret 3' / 'capo 3' / 'Capo. fret 3' written on the tab -> 3; no capo mentioned -> 0."""
    m = re.search(r"capo\W*(?:on\s+)?(?:fret\s*)?(\d+)", text, re.I)
    return int(m.group(1)) if m else 0


assert capo_of("Tuning: Standard\nCapo: Fret 3") == 3 and capo_of("Capo. fret 3") == 3 and capo_of("e|-0-|") == 0


def midis(columns):
    """Columns -> the pitches as MIDI numbers (fret + open-string pitch), same shape. With a capo these are
    capo-relative pitches (real pitch minus the capo), matching make_tab(capo=...)."""
    from tab import OPEN_STRINGS
    return [[OPEN_STRINGS[s] + f for s, f in col] for col in columns]


_EXAMPLE = """
Intro  (Am)
e|-------0-------|---12---|
B|-----1---1-----|---13---|
G|---2-------2---|---12---|
D|-2-------------|---10---|
A|---------------|--------|
E|---------------|--------|
"""
assert parse("e|-0h2-5/7-12b14r12-x-|\n" + "B|---------------------|\n" * 5) == [[(5, f)] for f in (0, 2, 5, 7, 12)]
assert parse(_EXAMPLE.replace("e|", "E|", 1)) == parse(_EXAMPLE)  # "E" on top still = high e
assert parse(_EXAMPLE) == [[(2, 2)], [(3, 2)], [(4, 1)], [(5, 0)], [(4, 1)], [(3, 2)], [(2, 10), (3, 12), (4, 13), (5, 12)]]


if __name__ == "__main__":
    from tab import render
    cols = parse(open(sys.argv[1]).read())
    print(f"{len(cols)} columns, {sum(map(len, cols))} notes\n")
    for i in range(0, len(cols), 32):
        print(render(cols[i:i + 32]) + "\n")
