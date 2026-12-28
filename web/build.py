"""Puts the page together in site/: its own files, Pyodide, the font, the Python package and the samples.

Nothing is loaded from another address when the page runs, so everything it needs has to be here.
"""

import json
import shutil
import sys
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import files as files_of
from pathlib import Path

WEB = Path(__file__).parent
ROOT = WEB.parent
SITE = ROOT / "site"
MODULES = WEB / "node_modules"
PYODIDE = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json", "python_stdlib.zip")
FONTS = MODULES / "@fontsource-variable" / "archivo"


def main() -> None:
    shutil.rmtree(SITE, ignore_errors=True)
    for folder in ("pyodide", "fonts"):
        (SITE / folder).mkdir(parents=True)

    for name in ("index.html", "style.css", "icon.svg", "app.js", "engine.js", "names.js"):
        shutil.copy(WEB / name, SITE)
    for name in PYODIDE:
        shutil.copy(MODULES / "pyodide" / name, SITE / "pyodide")
    for subset in ("latin", "latin-ext"):
        shutil.copy(FONTS / "files" / f"archivo-{subset}-wght-normal.woff2", SITE / "fonts" / f"archivo-{subset}.woff2")
    shutil.copy(FONTS / "LICENSE", SITE / "fonts")

    samples = {path.name: path.read_text(encoding="utf-8") for path in sorted((ROOT / "ornekler").glob("*.xml"))}
    (SITE / "ornekler.json").write_text(json.dumps(samples), encoding="utf-8")

    with zipfile.ZipFile(SITE / "python.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(WEB / "bridge.py", "bridge.py")
        for path in sorted((ROOT / "src").rglob("*.py")):
            archive.write(path, path.relative_to(ROOT / "src").as_posix())
        # The version locked in uv.lock, together with its licence.
        for file in files_of("defusedxml"):
            if file.suffix != ".pyc" and ".." not in file.parts:
                archive.write(file.locate(), file.as_posix())

    size = sum(path.stat().st_size for path in SITE.rglob("*") if path.is_file())
    print(f"site/ hazır, {size / 1024 / 1024:.1f} MB")


class Handler(SimpleHTTPRequestHandler):
    # Windows may call .mjs plain text, and a browser does not run a module that is served as such.
    extensions_map = SimpleHTTPRequestHandler.extensions_map | {".mjs": "text/javascript", ".js": "text/javascript"}


def serve() -> None:
    with ThreadingHTTPServer(("127.0.0.1", 5201), partial(Handler, directory=SITE)) as server:
        print("http://127.0.0.1:5201", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
    if "--serve" in sys.argv:
        serve()
