# PyInstaller spec for the desktop app: `pyinstaller packaging/schemagen.spec` (build.ps1 runs it). See docs/decisions.md D70-D74.
# onedir (not onefile): a onefile exe unpacks ~100 MB to %TEMP% on every start; onedir starts at once and the installer packs it anyway.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

HERE = Path(SPECPATH)
ROOT = HERE.parent
ASSETS = HERE / "assets"
EXAMPLE = next(p for p in (ROOT / "examples" / "aircraft", ROOT / "examples" / "demo") if (p / "schemagen.yml").exists())

ICON = ASSETS / "icon.ico"  # stream C's black-and-white bolt, 16-256 px: exe, window and installer
datas = [
    (str(ROOT / "schemagen" / "app" / "static"), "schemagen/app/static"),
    (str(ROOT / "schemagen" / "core" / "data"), "schemagen/core/data"),
    (str(ROOT / "schemagen" / "templates"), "schemagen/templates"),
    (str(ROOT / "schemagen" / "drawing" / "fonts"), "schemagen/drawing/fonts"),  # Inter for the drawing engine (style.font_files)
    (str(EXAMPLE), f"examples/{EXAMPLE.name}"),
    (str(ICON), "assets"),  # the window icon (desktop.py reads assets/icon.ico)
]
datas += [(str(p), "assets") for p in ASSETS.glob("icon-*.png")]

# the drawings an export writes are read back (D135): pdfplumber reads its character maps and pdfium from data files
extra_bins, extra_hidden = [], []
for pkg in ("pdfminer", "pypdfium2", "pypdfium2_raw"):
    d, b, h = collect_all(pkg)
    datas += d; extra_bins += b; extra_hidden += h

# WireViz is GPL-3.0 and only ever run as a command: it, and what only it needs, never ships in the bundle (Pillow does: reportlab imports it).
EXCLUDES = ["wireviz", "graphviz", "tkinter", "_tkinter", "matplotlib", "IPython", "pytest", "hypothesis", "setuptools", "pip",
            "webview.platforms.qt", "webview.platforms.gtk", "webview.platforms.cef", "webview.platforms.android", "webview.platforms.cocoa"]

# the overview's compiled search (D138): without it the app works but a big overview takes minutes, so an installer is not built without it
if not list((ROOT / "schemagen" / "drawing").glob("_route*.pyd")) + list((ROOT / "schemagen" / "drawing").glob("_route*.so")):
    raise SystemExit("schemagen/drawing/_route is not compiled: install a C compiler (Visual Studio Build Tools), then `pip install -e .` again")

a = Analysis([str(HERE / "launch.py")], pathex=[str(ROOT)], datas=datas, binaries=extra_bins, excludes=EXCLUDES,
             hiddenimports=["schemagen.app.server", "schemagen.drawing._route", "uvicorn.lifespan.on", "uvicorn.protocols.http.h11_impl", "uvicorn.loops.asyncio", *extra_hidden])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="schemagen", icon=str(ICON), console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="schemagen", upx=False)
