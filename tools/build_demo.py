"""Build the demo website: the app's own page, minus the parts that need the models.

    python3 tools/build_demo.py        # writes demo-site/, plain files that any free host can serve

It copies web/static, swaps the upload form for a short intro, and adds the "how it works" part (web/demo/).
The app's page stays the only source, so a change to the app shows up here after a rebuild.
A video at web/demo/demo.mp4 is added above the example when it exists.
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC, OUT)

    before, form, after = cut(read(SRC, "index.html"), '      <div class="form" id="input">', '      <div class="foot">')
    # app.js still looks up the form's inputs, so they stay in the page, hidden and switched off
    spare = form.replace('class="form" id="input"', 'id="spare" hidden inert')
    page = before + read(ADD, "hero.html") + spare + after
    film = ""
    if os.path.exists(os.path.join(ADD, "demo.mp4")):
        shutil.copy(os.path.join(ADD, "demo.mp4"), OUT)
        film = '  <section class="film" id="film"><video src="demo.mp4" controls playsinline preload="metadata"></video></section>\n\n'
    page = page.replace('  <main id="page"', film + '  <main id="page"', 1)
    page = page.replace("  </main>\n", "  </main>\n\n" + read(ADD, "how.html"), 1)
    write("index.html", page)
    write("style.css", read(SRC, "style.css") + read(ADD, "demo.css"))
    write("app.js", read(SRC, "app.js") + read(ADD, "demo.js"))
    print("Built demo-site/")


if __name__ == "__main__":
    main()
