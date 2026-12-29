"""The overview of a big project is drawn and checked in a second process while the app draws the other sheets (D138): it takes as long as all the chapters together,
and Python runs one of the two at a time. The second process reads the project itself; when it cannot start, fails, or read other files than the app did, the export
draws the overview as it always did. The result is the same file, byte for byte."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

MIN = 150         # wires: a smaller overview is drawn before a second process has started
FLAG = "--overview-aside"
RESULT = "overview.json"


def _cores() -> int:
    try: return len(os.sched_getaffinity(0))      # type: ignore[attr-defined,unused-ignore]
    except AttributeError: return os.cpu_count() or 1


class Aside:
    """An overview being drawn next door: `take` waits for it, `stop` ends it."""

    def __init__(self, st: Any):
        self.folder = Path(tempfile.mkdtemp(prefix="schemagen-aside-"))
        self.proc: subprocess.Popen[bytes] | None = None
        args = [str(st.cfg.root), str(self.folder), json.dumps(st.stamp)]
        cmd = [sys.executable, FLAG, *args] if getattr(sys, "frozen", False) else [sys.executable, "-m", "schemagen.app.aside", *args]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(x for x in (str(Path(__file__).resolve().parents[2]), os.environ.get("PYTHONPATH", "")) if x))
        try: self.proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError: pass

    def take(self, st: Any, to: Path) -> list[str] | None:
        """Puts the finished overview at `to` and returns the pages it could not draw; None: there is none, draw it here."""
        if self.proc is None: return None
        while self.proc.poll() is None: time.sleep(0.05)      # not wait(): a cancelled export has to get out of here
        try:
            r = json.loads((self.folder / RESULT).read_text(encoding="utf-8"))
            if self.proc.returncode or r["sha"] != sha(self.folder / "whole-project-overview.pdf"): return None
            shutil.move(str(self.folder / "whole-project-overview.pdf"), str(to))
        except (OSError, ValueError, KeyError): return None
        st._overview_check = (r["sha"], r["findings"])
        return list(r["lost"])

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None: self.proc.kill(); self.proc.wait()
        shutil.rmtree(self.folder, ignore_errors=True)


def start(st: Any) -> Aside | None:
    return Aside(st) if len(st.m.conductors) >= MIN and _cores() > 1 else None


def sha(p: Path) -> str: return hashlib.sha256(p.read_bytes()).hexdigest()


def checked(st: Any, pdf: Path) -> list[dict[str, Any]] | None:
    """What the check said of this very file next door; None when it was not checked there."""
    kept = getattr(st, "_overview_check", None)
    return kept[1] if kept and pdf.is_file() and kept[0] == sha(pdf) else None


def main(argv: list[str]) -> int:
    """The second process: <project> <folder> <the stamp of the files the app has read>."""
    from ..drawing.engine import export, meta
    from ..drawing.overview import draw
    from ..verify import check_drawings
    from .diagrams import lost
    from .server import State
    root, folder, stamp = argv[0], Path(argv[1]), json.loads(argv[2])
    st = State(root)
    if json.loads(json.dumps(st.stamp)) != stamp: return 3
    g = draw(st, meta(st.cfg))
    export(g, folder / "whole-project-overview.pdf")
    r = check_drawings(st.cfg.root, folder)
    (folder / RESULT).write_text(json.dumps(dict(sha=sha(folder / "whole-project-overview.pdf"), lost=lost(g), findings=r["findings"])), encoding="utf-8")
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
