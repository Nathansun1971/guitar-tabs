"""Build the demo website: the app's own page, minus the parts that need the models.

    python3 tools/build_demo.py        # writes demo-site/, plain files that any free host can serve

It copies web/static, swaps the upload form for a short intro, plays the demo songs (tools/make_demo_songs.py) and adds
the "how it works" part (web/demo/).
The app's page stays the only source, so a change to the app shows up here after a rebuild.
A video at web/demo/demo.mp4 is added above the example when it exists.
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://guitar-tab-demo.vercel.app/"  # link previews need the picture's full address
SRC, ADD, OUT = (os.path.join(ROOT, p) for p in ("web/static", "web/demo", "demo-site"))


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def write(name, text):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(text)


def cut(text, start, end):
    """Split text into (before, the part from start up to end, after). Fails loudly if the page changed."""
    i = text.index(start)
    j = text.index(end, i)
    return text[:i], text[i:j], text[j:]


def swap(text, old, new):
    """Replace something that must be there exactly once. Fails loudly if the page changed."""
    assert text.count(old) == 1, f"expected one {old!r}, found {text.count(old)}"
    return text.replace(old, new)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC, OUT)

    before, form, after = cut(read(SRC, "index.html"), '      <div class="form" id="input">', '      <div class="foot">')
    # app.js still looks up the form's inputs, so they stay in the page, hidden and switched off
    spare = form.replace('class="form" id="input"', 'id="spare" hidden inert')
    page = before + read(ADD, "hero.html") + spare + after
    # the demo's own songs: a picker above the title, and the player's hand above ours
    page = swap(page, '      <div class="head">', read(ADD, "songs.html") + '      <div class="head">')
    page = swap(page, '          <svg id="liveNeck"', read(ADD, "real_neck.html") + '          <svg id="liveNeck"')
    page = swap(page, 'notes playing now"></svg>\n', 'notes playing now"></svg>\n' + read(ADD, "match.html"))
    page = swap(page, '      <audio id="audio"', read(ADD, "credit.html") + '      <audio id="audio"')
    page = swap(page, 'title="The recording">Recording<', 'title="The real recording">Original<')
    shutil.rmtree(os.path.join(OUT, "example"))
    os.mkdir(os.path.join(OUT, "songs"))
    for name in os.listdir(os.path.join(ADD, "songs")):
        if name.endswith((".m4a", "S.md")) or name in ("jazz.json", "funk.json", "ballad.json"):
            shutil.copy(os.path.join(ADD, "songs", name), os.path.join(OUT, "songs"))
    page = swap(page, 'property="og:image" content="preview.png"', f'property="og:image" content="{SITE}preview.jpg"')
    page = swap(page, '  <meta property="og:type"', f'  <meta property="og:url" content="{SITE}">\n  <meta property="og:type"')
    os.remove(os.path.join(OUT, "preview.png"))  # that one shows the app's form; the demo has its own picture
    shutil.copy(os.path.join(ADD, "preview.jpg"), OUT)
    film = ""
    if os.path.exists(os.path.join(ADD, "demo.mp4")):
        shutil.copy(os.path.join(ADD, "demo.mp4"), OUT)
        film = '  <section class="film" id="film"><video src="demo.mp4" controls playsinline preload="metadata"></video></section>\n\n'
    page = page.replace('  <main id="page"', film + '  <main id="page"', 1)
    page = page.replace("  </main>\n", "  </main>\n\n" + read(ADD, "how.html"), 1)
    write("index.html", page)
    write("style.css", read(SRC, "style.css") + read(ADD, "demo.css"))
    write("app.js", swap(read(SRC, "app.js"), "example/greensleeves.json", "songs/jazz.json") + read(ADD, "demo.js"))
    print("Built demo-site/")


if __name__ == "__main__":
    main()
