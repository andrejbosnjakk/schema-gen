"""The app's wiring diagrams, drawn by schemagen's own engine (docs/drawing-model.md): one scope as SVG sheets, one scope as a PDF, the whole set
(a PDF per component plus one book with the symbol sheet first)."""
from __future__ import annotations

import shutil
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from ..drawing import index as I
from ..drawing import toc
from ..drawing.engine import draw, export, meta, stem
from ..drawing.render_pdf import Book
from ..drawing.render_svg import svg
from ..drawing.scope import members, parse
from ..drawing.sheet import symbol_sheet
from . import userdata
from .errors import AppError
from .workspace import _natural

VIEW_MAX = 25  # components in one viewer scope


def geometry(st: Any, scope: str) -> Any:
    """The A3 drawing of `scope`; a scope the engine does not know becomes a plain message."""
    try: return draw(st, scope, "A3", meta(st.cfg))
    except ValueError as e: raise AppError("bad-request", f"{str(e).rstrip('.').capitalize()}.") from None


def sheets(st: Any, scope: str) -> dict[str, Any]:
    """`{title, scope, sheets: [svg, ...]}` for the viewer. A scope of more than VIEW_MAX components is not drawn here (it runs minutes inside one
    request, and every sheet's SVG would be held at once): it is saved as PDF, which is a background job."""
    try: n = len(members(st, parse(scope))[0])
    except ValueError as e: raise AppError("bad-request", f"{str(e).rstrip('.').capitalize()}.") from None
    if n > VIEW_MAX: raise AppError("bad-request", f"That is {n} components, too many to show at once. Save it as PDF: the export runs in the background.")
    g = geometry(st, scope)
    return dict(title=g["drawing"]["title"], scope=g["drawing"]["scope"], sheets=[svg(g, i) for i in range(len(g["sheets"]))])


def export_one(st: Any, scope: str, out: Path) -> list[str]:
    """Writes `scope` as `<out>/drawings/<name>.pdf`; returns the file's path relative to `out`."""
    g = geometry(st, scope)
    (out / "drawings").mkdir(parents=True, exist_ok=True)
    export(g, out / "drawings" / f"{stem(g['drawing']['scope'])}.pdf")
    return [f"drawings/{stem(g['drawing']['scope'])}.pdf"]


def export_overview(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None) -> list[str]:
    """Writes `<out>/overview.pdf`: three pages (power distribution, CAN network, all wires) drawn by the overview engine; returns the file's name."""
    from ..drawing.overview import draw as overview
    progress(0, 1, "overview")
    stage = Path(tempfile.mkdtemp(prefix="schemagen-overview-"))
    try:
        export(overview(st, meta(st.cfg)), stage / "overview.pdf")
        out.mkdir(parents=True, exist_ok=True)
        shutil.move(str(stage / "overview.pdf"), str(out / "overview.pdf"))
    finally: shutil.rmtree(stage, ignore_errors=True)
    return ["overview.pdf"]


def _zone_front(st: Any, info: dict[str, Any]) -> list[tuple[str, list[Any]]]:
    """The manual's zone pages before the drawings, as (bookmark, sheets); none when the project has no zones."""
    from ..drawing import zonemap
    if not zonemap.zones(st): return []
    return [("Zone map", zonemap.zone_map(st, info)), ("Disconnects", zonemap.disconnect_pages(st, info))]


class Cancelled(BaseException):
    """Raised inside an export job's thread to stop it (not an Exception: a drawing's `except Exception` must not swallow it)."""


def manual_scopes(st: Any) -> list[str]:
    """The wiring manual's drawings (D120): one per sub-system key with wired components, then `subsystem:unassigned` when equipment has none."""
    from ..drawing.scope import HUBS, UNASSIGNED
    wired = {t.device for cd in st.m.conductors for t in (cd.from_, cd.to)}
    cs = [c for c in st.m.components if c.raw in wired and c.kind not in ("splice", "harness")]
    keys = sorted({c.key for c in cs if c.key} | {k for c in cs for k in c.power}, key=_natural)
    return [f"subsystem:{k}" for k in keys] + ([f"subsystem:{UNASSIGNED}"] if any(not c.key and c.kind not in HUBS for c in cs) else [])


def export_manual(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None) -> tuple[list[str], list[str]]:
    """`<out>/wiring-manual.pdf`: the symbol sheet, the contents, then a drawing per sub-system in key order, bookmarked (D120)."""
    return export_all(st, out, progress, manual_scopes(st), "wiring-manual.pdf", by_key=True)


def export_all(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None, scopes: list[str] | None = None,
               book_name: str = "wiring-diagrams.pdf", by_key: bool = False) -> tuple[list[str], list[str]]:
    """A PDF per component and harness connector that has wires (`<out>/drawings/`) and `<out>/wiring-diagrams.pdf`: the symbol sheet, the table of contents
    (every drawing by display name with its sheet count and the book page it starts on), then the drawings in that order. Each drawing is written to disk
    and added to the book as soon as it is drawn, then dropped: memory stays at one drawing. Rendered aside and moved on success: a failure or a cancel leaves
    nothing in `out`. A drawing that cannot be drawn is logged and left out; returns (files, ids of the components that failed). Only when none could be
    drawn is it an error. progress(n, N, id) is called before each drawing."""
    stage = Path(tempfile.mkdtemp(prefix="schemagen-drawings-"))
    try:
        cs = scopes or [f"component:{c.id}" for c in sorted(st.m.components, key=lambda c: _natural(c.id)) if c.kind != "splice"]  # a splice is drawn inside its runs  # noqa: E501
        info: dict[str, Any] = {}
        failed: list[str] = []
        where: dict[tuple[str, str, str], list[int]] = {}
        count: dict[str, tuple[str, int]] = {}
        for n, sc in enumerate(cs):   # first pass: where does each drawing put each conductor (flags name the sheet of their far end)
            did = sc.partition(":")[2]
            progress(n, 2 * len(cs), did)
            try:
                g: Any = draw(st, sc, "A3", meta(st.cfg), I.guess)
                where.update(I.index_of(g))
                if any(sh["wires"] or sh["flags"] for sh in g["sheets"]): count[did] = (g["drawing"]["title"], len(g["sheets"])); info = dict(g["drawing"])
            except Exception:
                userdata.log().exception("wiring diagram of %s could not be drawn", did)
                failed.append(did)
        sheets_of: I.Where = lambda d, cid, ref: where.get((d, cid, ref)) or where.get((d, cid, ""), [])  # noqa: E731
        done = 0
        for attempt in range(2):     # the contents are written first from the first pass's sheet counts; if a count changed, once more with the real ones
            if (stage / "drawings").exists(): shutil.rmtree(stage / "drawings")
            (stage / "drawings").mkdir()
            order = [(t, i, k) for i, (t, k) in sorted(count.items(), key=lambda x: _natural(x[0]) if x[0] != "unassigned" else ["~"])] if by_key                 else toc.order([(t, i, k) for i, (t, k) in count.items()])  # noqa: E501
            book = Book(stage / book_name, symbol_sheet()["drawing"].get("title", ""), meta(st.cfg)["date"])
            book.add(symbol_sheet())
            front = _zone_front(st, info) if by_key else []   # the manual: zone map and disconnect table after the contents (1.3b)
            pages = toc.sheets(order, info, 3 + len(toc.split(order)) + sum(len(z) for _, z in front) + 1)
            book.add(dict(version=1, drawing=info, sheets=pages))   # type: ignore[arg-type,typeddict-item]
            for title, z in front: book.add(dict(version=1, drawing=info, sheets=z), title)  # type: ignore[arg-type,typeddict-item]
            kind = {sc.partition(":")[2]: sc.partition(":")[0] for sc in cs}
            actual: dict[str, tuple[str, int]] = {}
            done = 0
            for n, (_, cid, _) in enumerate(order):
                g = None  # the previous drawing is dropped before the next one is built
                progress(len(cs) + n, 2 * len(cs), cid)
                try:
                    g = draw(st, f"{kind[cid]}:{cid}", "A3", meta(st.cfg), sheets_of)
                    export(g, stage / "drawings" / f"{stem(g['drawing']['scope'])}.pdf")
                    book.add(g, g["drawing"]["title"] if by_key else "")
                    actual[cid] = (g["drawing"]["title"], len(g["sheets"]))
                    done += 1
                except Exception:
                    userdata.log().exception("wiring diagram of %s could not be drawn", cid)
                    failed.append(cid)
            if actual == count or attempt: break
            count = actual
        if by_key and done and _zone_front(st, info):
            from ..drawing import zonemap
            book.add(dict(version=1, drawing=info, sheets=zonemap.crossing_pages(st, info)), "Zone crossings to resolve")  # type: ignore[arg-type,typeddict-item]
        progress(2 * len(cs), 2 * len(cs), "overview")
        if done:
            from ..drawing.overview import draw as overview
            export(overview(st, meta(st.cfg)), stage / "overview.pdf")
            from ..exporters.assurance import report, to_html
            (stage / "assurance.html").write_text(to_html(report(st.L)), encoding="utf-8")     # is the wiring sound, layer by layer (D118)
        if not done: raise AppError("bad-request", "No component has wires to draw." if not failed else f"None of the {len(failed)} wiring diagrams could be drawn.")
        book.close()
        files = sorted(str(p.relative_to(stage)).replace("\\", "/") for p in stage.rglob("*") if p.is_file())
        for f in files:
            (out / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stage / f), str(out / f))
        return files, list(dict.fromkeys(failed))
    finally: shutil.rmtree(stage, ignore_errors=True)


class Job:
    """One export running in its own thread, so the request that starts it answers at once and the app stays usable. `status()` is what GET shows
    (n of N drawings done, the one being drawn, state running|done|failed|cancelled, the ids that failed); `cancel()` stops the thread within
    a moment, wherever it is (the engine is not asked to cooperate), and the staging folder is removed by the export's own `finally`."""

    def __init__(self, work: Callable[[Job], tuple[list[str], list[str]]], folder: Path):
        self.id, self.folder, self.state = uuid.uuid4().hex[:8], folder, "running"
        self.n, self.N, self.current, self.error = 0, 0, "", ""
        self.files: list[str] = []
        self.failed: list[str] = []
        self.stop = False
        self.thread = threading.Thread(target=self._run, args=(work,), daemon=True)
        self.thread.start()

    def progress(self, n: int, N: int, cur: str) -> None:
        if self.stop: raise Cancelled()
        self.n, self.N, self.current = n, N, cur

    def _run(self, work: Callable[[Job], tuple[list[str], list[str]]]) -> None:
        try: self.files, self.failed = work(self); self.state = "done"
        except Cancelled: self.state = "cancelled"
        except BaseException as e:  # noqa: BLE001  (the user gets a plain sentence, the log the cause)
            from .errors import convert
            self.error, self.state = convert(e, "export").message, "failed"
        finally: self.stop = True

    def cancel(self) -> None:
        if self.state != "running": return
        self.stop = True
        if self.thread.is_alive() and self.thread.ident:
            import ctypes
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(self.thread.ident), ctypes.py_object(Cancelled))

    def status(self) -> dict[str, Any]:
        return dict(job=self.id, state=self.state, n=self.n, N=self.N, current=self.current, failed=list(self.failed),
                    **(dict(folder=str(self.folder), files=self.files) if self.state == "done" else dict(error=self.error) if self.state == "failed" else {}))
