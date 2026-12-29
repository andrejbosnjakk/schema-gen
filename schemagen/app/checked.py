"""Every drawing the app exports is read back before it is handed over (D135): the PDFs are written aside, the independent verifier (`schemagen.verify`)
compares them with the wire list, and the files are moved to the output folder together with its verdict, `drawing-check.txt`."""
from __future__ import annotations

import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import aside, refresh, userdata

REPORT = "drawing-check.txt"
SHOWN = 200      # findings listed in the report


def run(st: Any, out: Path, work: Callable[[Path], tuple[list[str], list[str]]], note: Callable[[str], None] = lambda s: None) -> tuple[list[str], list[str], dict[str, Any]]:  # noqa: E501
    """Runs an export (`work(folder)` -> files, what could not be drawn) into a folder aside, checks it, moves it to `out`. Returns (files, failed, verdict)."""
    stage = Path(tempfile.mkdtemp(prefix="schemagen-export-"))
    try:
        files, failed = work(stage)
        note("checking the drawings")
        v = verdict(st, stage, failed)
        (stage / REPORT).write_text(report(st, v, files), encoding="utf-8")
        for f in [*files, REPORT]:
            (out / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stage / f), str(out / f))
        return [*files, REPORT], failed, v
    finally: shutil.rmtree(stage, ignore_errors=True)


def verdict(st: Any, folder: Path, failed: list[str]) -> dict[str, Any]:
    """{ok, text, problems, hard_to_read}. ok: True the PDFs say what the wire list says; False they do not, or something could not be drawn; None nobody
    looked (the reader is missing, or it does not know this kind of drawing). text: one sentence for the user. A failing check never fails the export."""
    try: found, seen = _findings(st, folder)
    except Exception:  # noqa: BLE001
        userdata.log().exception("the exported drawings could not be checked")
        return dict(ok=False if failed else None, text=_lost(failed) + "These drawings were not checked against your sheet: the check did not run.", problems=[], hard_to_read=0)  # noqa: E501
    from ..verify import HARD
    gone = {f"overview-{k}" for k, t in enumerate(("power distribution", "can network", "all wires"), 1) if f"overview, {t}" in failed}
    gone |= {f"{k}-{x}" for x in failed for k in ("subsystem", "component")}
    found = [f for f in found if str(f["drawing"] or "").rsplit("/", 1)[-1] not in gone]       # what could not be drawn is said once, not wire by wire
    bad = [f for f in found if f["kind"] in HARD]
    soft = len(found) - len(bad)
    where = sorted({_name(f) for f in bad})
    left = sum(i.rule == "row-incomplete" for i in st.issues)
    rows = f" {left} unfinished {'row' if left == 1 else 'rows'} of the sheet {'is' if left == 1 else 'are'} not drawn." if left else ""
    if refresh.stamp(st.cfg) != st.stamp:
        text = "The sheet has changed since it was opened, so these drawings are out of date. Refresh, then export again."
    elif bad: text = f"Do not use {_list(where)}: {'it does' if len(where) == 1 else 'they do'} not match your sheet ({len(bad)} {'difference' if len(bad) == 1 else 'differences'})."  # noqa: E501
    elif failed: text = "The rest matches your sheet."
    elif not seen: return dict(ok=False if failed else None, text=_lost(failed) + "This kind of drawing is not checked against your sheet.", problems=[], hard_to_read=0)  # noqa: E501
    else: text = "Checked: the drawings match your sheet."
    return dict(ok=not bad and not failed and refresh.stamp(st.cfg) == st.stamp, text=_lost(failed) + text + rows, problems=[dict(at=_name(f), msg=f["msg"]) for f in (bad + [f for f in found if f not in bad])[:SHOWN]], hard_to_read=soft)  # noqa: E501


def _findings(st: Any, folder: Path) -> tuple[list[dict[str, Any]], bool]:
    """The verifier's findings on the PDFs of the folder, and whether it knew any of them."""
    from ..verify import check_drawings, check_pdf
    from ..verify import expect as X
    pdfs = [p for p in folder.rglob("*.pdf")]
    if len(pdfs) == 1 and pdfs[0].parent.name == "drawings":     # one drawing on its own: what it shows, not whether every wire of the project is somewhere
        ex = X.read(st.cfg.root)
        d = check_pdf(pdfs[0], ex)
        known = ex.scope(d.scope) is not None
        return (list(d.findings) if known else []), known
    ov = aside.checked(st, folder / "whole-project-overview.pdf")              # the overview was read back where it was drawn (aside.py)
    r = check_drawings(st.cfg.root, folder, overview=ov is None)
    return r["findings"] + (ov or []), bool(r["drawings"]) or ov is not None


def _name(f: dict[str, Any]) -> str:
    d = str(f.get("drawing") or "the manual").rsplit("/", 1)[-1]
    return d.partition("-")[2] + (f" sheet {f['sheet']}" if f.get("sheet") else "") if d.partition("-")[0] in ("subsystem", "component", "selection") else \
        {"overview-1": "the overview's power page", "overview-2": "the overview's CAN page", "overview-3": "the overview's all-wires page"}.get(d, d)


def _list(xs: list[str]) -> str:
    return ", ".join(xs[:3]) + (f" and {len(xs) - 3} more" if len(xs) > 3 else "")


def _lost(failed: list[str]) -> str:
    return f"Could not be drawn: {_list(failed)}. " if failed else ""


def report(st: Any, v: dict[str, Any], files: list[str]) -> str:
    """The verdict as a text file that goes with the drawings."""
    from .. import __version__
    from ..core.load import source_digest
    name, sha = source_digest(st.cfg)
    lines = [f"schemagen {__version__}: check of the drawings against {name} (#{sha[:8]})", "", v["text"], "", "Files: " + ", ".join(files)]
    if v["problems"]: lines += ["", "Findings:"] + [f"- {p['at']}: {p['msg']}" for p in v["problems"]]
    lines += ["", "What this check covers: whether the PDFs say what the wire sheet says. It cannot tell whether the sheet is right about the aircraft."]
    return "\n".join(lines) + "\n"
