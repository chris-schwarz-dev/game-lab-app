# game-lab app

Card games against trained bots, installable on a phone and playable offline. Non-commercial hobby project.

- Open the page, then "Add to Home screen" (Chrome menu). The first visit needs a network (about 28 MB).
- "Export data" shares every recorded decision and finished deal as JSON lines.
- The records live only on the phone: clearing the site's data deletes them.

## Build (on the PC with `../game-lab` and its trained runs)
`../game-lab/.venv/Scripts/python build.py` writes `www/`; `--no-wheel` keeps the compiled engines.
The C++ engines are compiled with Pyodide's tools in WSL: a venv in `~/pyodide-tools` with
`pyodide-build`, `pyodide xbuildenv install` and the matching emsdk.
`publish.sh` pushes `www/` to the `gh-pages` branch.
