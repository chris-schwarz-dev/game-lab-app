"""Builds the installable web app into www/ from ../game-lab (code and newest trained weights).

    ../game-lab/.venv/Scripts/python build.py            # everything
    ../game-lab/.venv/Scripts/python build.py --no-wheel # keep the compiled engines
The engines are compiled for the browser in WSL (~/pyodide-tools, see README.md).
"""
import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
LAB = ROOT.parent / "game-lab"
SRC, WWW, BUILD = ROOT / "src", ROOT / "www", ROOT / "build"
PYODIDE = "0.29.5"
CDN = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/"
GAMES = ("wizard", "schafkopf", "poker", "skipbo", "uno")
APP_FILES = {"ui": ("server.py", "games.py", "poker_hands.py"), "training": ("rulebots.py", "bots.py", "uno_skill.py")}


def wsl_path(path):
    p = path.resolve()
    return f"/mnt/{p.drive[0].lower()}{p.as_posix()[2:]}"


def build_wheel():
    """The C++ engines of game-lab as a Pyodide wheel."""
    stage = BUILD / "wheel"
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(LAB / "cpp", stage / "cpp")
    (stage / "gamelab").mkdir()
    shutil.copy(LAB / "gamelab" / "__init__.py", stage / "gamelab")
    (stage / "pyproject.toml").write_text("[build-system]\nrequires = ['setuptools', 'pybind11']\nbuild-backend = 'setuptools.build_meta'\n")
    (stage / "setup.py").write_text(
        "from pybind11.setup_helpers import Pybind11Extension\n"
        "from setuptools import setup\n"
        "setup(name='gamelab', version='1.0', packages=['gamelab'], ext_modules=[Pybind11Extension(\n"
        "    'gamelab._core', ['cpp/src/bindings.cpp'], include_dirs=['cpp/include'], cxx_std=17,\n"
        "    extra_compile_args=['-O3', '-fexceptions'], extra_link_args=['-fexceptions'])])\n", encoding="utf-8")
    script = (f"set -e; cd ~/pyodide-tools; . venv/bin/activate; . emsdk/emsdk_env.sh >/dev/null 2>&1; "
              f"rm -rf work && cp -r '{wsl_path(stage)}' work && cd work && pyodide build >build.log 2>&1 "
              f"|| {{ tail -30 build.log; exit 1; }}; cp dist/*.whl '{wsl_path(BUILD)}/'")
    for old in BUILD.glob("*.whl"):
        old.unlink()
    subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", "-c", script], check=True)


def export_models(out):
    """Actor (and critic) weights of the newest run of every game as float16."""
    import torch

    sys.path[:0] = [str(LAB), str(LAB / "training")]
    import nets
    import train

    skip = ("exploit", "oracle", "trial", "smoke")
    meta = {}
    for game in GAMES:
        found = [f for f in (LAB / "runs").glob(f"{game}*/latest.pt") if not any(k in f.parent.name for k in skip)]
        if not found:
            print(f"{game}: no trained model, the rule bot plays")
            continue
        path = max(found, key=lambda f: f.stat().st_mtime)
        ck = torch.load(path, map_location="cpu", weights_only=True)
        zeroed, scale = [], 1.0
        if game == "wizard":
            state = nets.load_actor(ck).state_dict()
            parts = {f"actor.{k}": v for k, v in state.items()}
            zeroed = nets.SCORE_FEATURES
        else:
            state = ck.get("actor", ck)
            parts = {f"actor.{k}": v for k, v in state.items()}
            if "critic" in ck and ck["critic"]["body.0.weight"].shape[1] == state["body.0.weight"].shape[1]:
                parts.update({f"critic.{k}": v for k, v in ck["critic"].items()})
            scale = train.GAMES[game]["scale"] or 1 / 20
        np.savez_compressed(out / f"{game}.npz", **{k: v.numpy().astype(np.float16) for k, v in parts.items()})
        about = f"{ck.get('decisions', 0) / 1e6:.0f}M training decisions ({path.parent.name})"
        meta[game] = {"about": about, "zeroed": zeroed, "scale": scale}
        print(f"{game}: {about}")
    (out / "models.json").write_text(json.dumps(meta))


def fetch_pyodide():
    cache = BUILD / f"pyodide-{PYODIDE}"
    cache.mkdir(parents=True, exist_ok=True)

    def get(name):
        if not (cache / name).exists():
            print("downloading", name)
            urllib.request.urlretrieve(CDN + name, cache / name)
        return cache / name

    lock = json.loads(get("pyodide-lock.json").read_text())
    numpy = lock["packages"]["numpy"]
    for name in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip"):
        get(name)
    if hashlib.sha256(get(numpy["file_name"]).read_bytes()).hexdigest() != numpy["sha256"]:
        raise SystemExit("numpy download does not match the lock file")
    return cache


def icon(path, size):
    """A green square with a white spade, written without an image library."""
    y, x = np.mgrid[0:size, 0:size] / size * 2 - 1
    y = -y
    lobes = ((np.abs(x) - 0.24) ** 2 + (y + 0.02) ** 2 < 0.27 ** 2)
    tip = (y >= 0.02) & (y <= 0.62) & (np.abs(x) <= (0.62 - y) * 0.82)
    stem = (y < -0.1) & (y > -0.55) & (np.abs(x) < 0.05 + (-0.1 - y) * 0.3)
    image = np.full((size, size, 3), (20, 64, 44), np.uint8)
    image[lobes | tip | stem] = (253, 252, 247)
    raw = b"".join(b"\0" + row.tobytes() for row in image)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def page():
    """game-lab's page with its requests going to the worker."""
    html = (LAB / "ui" / "index.html").read_text(encoding="utf-8")

    def sub(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise SystemExit(f"index.html changed: expected exactly one {old!r}")
        html = html.replace(old, new)

    start, end = html.index("async function call(path, body) {"), html.index("function showError(")
    html = html[:start] + (
        "async function call(path, body) {\n  const {status, data} = await appRequest(path, body);\n"
        "  if (status !== 200) return showError(data.error);\n  receive(data);\n}\n") + html[end:]
    sub('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex">\n<meta name="theme-color" content="#14402c">\n<link rel="manifest" href="manifest.webmanifest">')
    sub("</style>", '</style>\n<link rel="stylesheet" href="mobile.css">')
    sub("<script>\nconst RULES", '<script src="mobile.js"></script>\n<script>\nconst RULES')
    sub("const z = Math.max(0.7,", "const z = innerWidth < 900 ? 1 : Math.max(0.7,")
    sub("(100 / z) + 'vh'", "innerWidth < 900 ? '' : (100 / z) + 'vh'")
    return html


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-wheel", action="store_true")
    args = ap.parse_args()
    BUILD.mkdir(exist_ok=True)
    if not args.no_wheel or not list(BUILD.glob("*.whl")):
        build_wheel()
    shutil.rmtree(WWW, ignore_errors=True)
    (WWW / "pyodide").mkdir(parents=True)
    for f in fetch_pyodide().iterdir():
        shutil.copy(f, WWW / "pyodide")
    wheel = next(BUILD.glob("*.whl"))
    shutil.copy(wheel, WWW)

    models = BUILD / "models"
    shutil.rmtree(models, ignore_errors=True)
    models.mkdir()
    export_models(models)
    with zipfile.ZipFile(WWW / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(SRC / "bridge.py", "bridge.py")
        z.write(SRC / "model.py", "ui/model.py")
        for folder, names in APP_FILES.items():
            for name in names:
                z.write(LAB / folder / name, f"{folder}/{name}")
        for f in models.iterdir():
            z.write(f, f"models/{f.name}")

    (WWW / "index.html").write_text(page(), encoding="utf-8")
    for name in ("worker.js", "mobile.js", "mobile.css"):
        shutil.copy(SRC / name, WWW)
    for size in (192, 512):
        icon(WWW / f"icon-{size}.png", size)
    (WWW / "manifest.webmanifest").write_text(json.dumps({
        "name": "game-lab", "short_name": "game-lab", "start_url": ".", "display": "standalone",
        "background_color": "#14402c", "theme_color": "#14402c",
        "icons": [{"src": f"icon-{s}.png", "sizes": f"{s}x{s}", "type": "image/png"} for s in (192, 512)]}))
    (WWW / "version.json").write_text(json.dumps({"wheel": wheel.name}))
    (WWW / ".nojekyll").write_text("")

    files = sorted(p.relative_to(WWW).as_posix() for p in WWW.rglob("*") if p.is_file() and p.name != ".nojekyll")
    digest = hashlib.sha256(b"".join((WWW / f).read_bytes() for f in files) + (SRC / "sw.js").read_bytes())
    sw = (SRC / "sw.js").read_text().replace("__VERSION__", digest.hexdigest()[:12])
    (WWW / "sw.js").write_text(sw.replace("__FILES__", json.dumps(["./", *files])))
    print(f"www/: {sum(p.stat().st_size for p in WWW.rglob('*') if p.is_file()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
