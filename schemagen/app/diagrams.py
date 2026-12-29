"""The app's wiring diagrams, drawn by schemagen's own engine (docs/drawing-model.md): one scope as SVG sheets, one scope as a PDF, the whole set
(a PDF per component plus one book with the symbol sheet first)."""
from __future__ import annotations

import copy
import json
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
from . import aside, userdata
from .errors import AppError
from .workspace import _natural

VIEW_MAX = 25  # components in one viewer scope


def geometry(st: Any, scope: str) -> Any:
    """The A3 drawing of `scope`; a scope the engine does not know becomes a plain message. A sub-system is its chapter of the wiring manual (D140)."""
    try: return subsystem(st, scope) if scope.startswith("subsystem:") else draw(st, scope, "A3", meta(st.cfg))
    except ValueError as e: raise AppError("bad-request", f"{str(e).rstrip('.').capitalize()}.") from None


def subsystem(st: Any, scope: str) -> Any:
    """The chapter of a sub-system (drawing/summary.py), kept until the project changes: the manual, the review edition and the viewer show the same one."""
    from ..drawing import summary
    memo: tuple[Any, dict[str, Any]] | None = getattr(st, "_summaries", None)
    if memo is None or memo[0] is not st.m: memo = st._summaries = (st.m, {})
    if scope not in memo[1]: memo[1][scope] = summary.draw(st, parse(scope)["ids"][0], meta(st.cfg))
    return copy.deepcopy(memo[1][scope])          # a book puts its own page numbers on the sheets


def sheets(st: Any, scope: str) -> dict[str, Any]:
    """`{title, scope, sheets: [svg, ...]}` for the viewer. A scope of more than VIEW_MAX components is not drawn here (it runs minutes inside one
    request, and every sheet's SVG would be held at once): it is saved as PDF, which is a background job. A chapter of the wiring manual (a
    sub-system) is always shown: its card links to it, and one draws in about a second."""
    try: n = len(members(st, parse(scope))[0])
    except ValueError as e: raise AppError("bad-request", f"{str(e).rstrip('.').capitalize()}.") from None
    if n > VIEW_MAX and not scope.startswith("subsystem:"):
        raise AppError("bad-request", f"That is {n} components, too many to show at once. Save it as PDF: the export runs in the background.")
    g = geometry(st, scope)
    return dict(title=g["drawing"]["title"], scope=g["drawing"]["scope"], sheets=[svg(g, i) for i in range(len(g["sheets"]))])


def export_one(st: Any, scope: str, out: Path) -> list[str]:
    """Writes `scope` as `<out>/drawings/<name>.pdf`; returns the file's path relative to `out`."""
    g = geometry(st, scope)
    (out / "drawings").mkdir(parents=True, exist_ok=True)
    export(g, out / "drawings" / f"{stem(g['drawing']['scope'])}.pdf")
    return [f"drawings/{stem(g['drawing']['scope'])}.pdf"]


def lost(g: Any) -> list[str]:
    """What an overview says it could not draw."""
    return [f"overview, {sh['lost'].lower()}" for sh in g["sheets"] if sh.get("lost")]


def placeholder(st: Any, scope: str, of: int = 1) -> Any:
    """The sheet that stands in a book for a chapter that could not be drawn: a reader must see that something is missing (D134)."""
    from ..drawing import symbols as S
    from ..drawing.geometry import SHEETS
    key = scope.partition(":")[2]
    info = dict(title=f"Sub-system {key}: NOT DRAWN", scope=scope, project=st.cfg.root.name, **{k: meta(st.cfg).get(k, "") for k in ("revision", "date", "drawn_by", "source")})  # noqa: E501
    sh = dict(n=1, of=of, size="A3", w_mm=SHEETS["A3"][0], h_mm=SHEETS["A3"][1], grid_mm=5.0, symbols=[], wires=[], texts=[], flags=[], rules=[], table=dict(sheet=1, rows=[]))  # noqa: E501
    sh.update(S.furniture(info, "A3", 1, of, [], ["THIS CHAPTER COULD NOT BE DRAWN.", "Its wires are in the wire sheet but not in this manual."]))
    return dict(version=1, drawing=info, sheets=[sh])


def _chapter(st: Any, sc: str, failed: list[str]) -> Any:
    """The drawing of a chapter; when it cannot be drawn, its placeholder, and its name in `failed`."""
    try: return subsystem(st, sc)
    except Exception:
        userdata.log().exception("wiring diagram of %s could not be drawn", sc)
        if (k := sc.partition(":")[2]) not in failed: failed.append(k)
        return placeholder(st, sc)


def export_overview(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None) -> tuple[list[str], list[str]]:
    """Writes `<out>/whole-project-overview.pdf`: three pages (power distribution, CAN network, all wires) drawn by the overview engine. Returns (the file's name, the pages that
    could not be drawn)."""  # noqa: E501
    from ..drawing.overview import draw as overview
    progress(0, 1, "overview")
    stage = Path(tempfile.mkdtemp(prefix="schemagen-overview-"))
    try:
        g = overview(st, meta(st.cfg))
        export(g, stage / "whole-project-overview.pdf")
        out.mkdir(parents=True, exist_ok=True)
        shutil.move(str(stage / "whole-project-overview.pdf"), str(out / "whole-project-overview.pdf"))
    finally: shutil.rmtree(stage, ignore_errors=True)
    return ["whole-project-overview.pdf"], lost(g)


def _zone_front(st: Any, info: dict[str, Any]) -> list[tuple[str, list[Any]]]:
    """The manual's zone pages before the drawings, as (bookmark, sheets); none when the project has no zones."""
    from ..drawing import zonemap
    if not zonemap.zones(st): return []
    return [("Zones", zonemap.zone_pages(st, info))]


class Cancelled(BaseException):
    """Raised inside an export job's thread to stop it (not an Exception: a drawing's `except Exception` must not swallow it)."""


def manual_scopes(st: Any) -> list[str]:
    """The wiring manual's drawings (D120): one per sub-system key with wired components, then `subsystem:unassigned` when equipment has none.
    With no key at all (an imported sheet without a component list) one per sub-system of the wires, as members() draws them."""
    from ..drawing.scope import HUBS, UNASSIGNED, by_wires
    wired = {t.device for cd in st.m.conductors for t in (cd.from_, cd.to)}
    cs = [c for c in st.m.components if c.raw in wired and c.kind not in ("splice", "harness")]
    if not any(c.key for c in st.m.components):
        bw = by_wires(st)
        return [f"subsystem:{k}" for k in sorted({bw[c.raw] for c in cs if c.raw in bw}, key=_natural)]
    keys = sorted({c.key for c in cs if c.key} | {k for c in cs for k in c.power}, key=_natural)
    return [f"subsystem:{k}" for k in keys] + ([f"subsystem:{UNASSIGNED}"] if any(not c.key and c.kind not in HUBS for c in cs) else [])


def chapter(st: Any, cid: str) -> dict[str, Any] | None:
    """The wiring manual's chapter that draws component `cid` and its first sheet there: {scope, title, sheet, sheets}; None when no
    chapter does. Each chapter's drawing is kept until the project changes."""
    from ..drawing.scope import UNASSIGNED, by_wires
    from .workspace import category
    c = st.ctx.comp_by_id.get(cid)
    if c is None: return None
    scopes = manual_scopes(st)
    key = category(st).get(c.raw, "") if any(x.key for x in st.m.components) else by_wires(st).get(c.raw, "")
    scope = f"subsystem:{key or UNASSIGNED}"
    if scope not in scopes: return None
    memo: tuple[Any, dict[str, tuple[str, list[str]]]] | None = getattr(st, "_chapters", None)
    if memo is None or memo[0] is not st.m: memo = st._chapters = (st.m, {})
    if scope not in memo[1]:
        g = geometry(st, scope)
        memo[1][scope] = (g["drawing"]["title"], [json.dumps(sh["symbols"]) for sh in g["sheets"]])
    title, sheets = memo[1][scope]
    n = next((i for i, s in enumerate(sheets) if f'"component:{cid}"' in s), None)
    return None if n is None else dict(scope=scope, title=title, sheet=n + 1, sheets=len(sheets))


def export_manual(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None) -> tuple[list[str], list[str]]:
    """`<out>/subsystem-wiring-diagrams.pdf`: the symbol sheet, the contents, then a chapter per sub-system in key order (its sheets and wire tables, D140), bookmarked. The overview of the whole project is an export of its own (D143)."""  # noqa: E501
    return export_all(st, out, progress, manual_scopes(st), "subsystem-wiring-diagrams.pdf", by_key=True)


def export_review(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None, failed: list[str] | None = None) -> tuple[Path, int]:
    """`<out>/wiring-manual-review.pdf`: the manual's sheets with the review edition's front and back matter (drawing/review.py), in its order: cover,
    how to read, zones, power distribution, the other sub-systems in `systems:` order, to be assigned (the list, then the unassigned chapter), zone
    crossings (when there are some), open findings. Every page says its page of the book; bookmarks per part, chapter and sheet. Returns (file, pages); a chapter that cannot be drawn is named in `failed`
    and has a page that says so."""  # noqa: E501
    failed = failed if failed is not None else []
    from ..drawing import power as P
    from ..drawing import review as R
    from ..drawing import zonemap
    from ..drawing.scope import UNASSIGNED
    scopes = manual_scopes(st)
    sysorder = list((st.cfg.raw.get("systems") or {}).keys())
    rank = lambda sc: (sysorder.index(sc[10:].split("-")[0]) if sc[10:].split("-")[0] in sysorder else len(sysorder), _natural(sc))  # noqa: E731
    power = [sc for sc in scopes if P.applies(st, dict(scope=dict(kind="subsystem", ids=[sc[10:]])))]
    rest = sorted((sc for sc in scopes if sc not in power and sc != f"subsystem:{UNASSIGNED}"), key=rank)
    late = [sc for sc in scopes if sc == f"subsystem:{UNASSIGNED}"]
    M = meta(st.cfg)
    gs: dict[str, Any] = {}
    for n, sc in enumerate(power + rest + late): progress(n, len(scopes), sc); gs[sc] = _chapter(st, sc, failed)
    info = dict(next(iter(gs.values()))["drawing"]) if gs else dict(M, project=st.cfg.root.name)
    zone = [("", zonemap.zone_pages(st, info, cross=False))] if zonemap.zones(st) else []
    cross = zonemap.crossing_pages(st, info) if zonemap.zones(st) and zonemap.crossings(st) else []
    assign, found = R.assign_pages(st, info), R.finding_pages(st, info)
    # (part, [(chapter or "", sheets)]); the cover and how-to-read are one page each
    book: list[tuple[str, list[tuple[str, list[Any]]]]] = [("Cover", [("", [None])]), ("How to read", [("", [None])])]
    if zone: book.append(("Zones", zone))
    if power: book.append(("Power distribution", [(gs[sc]["drawing"]["title"], gs[sc]["sheets"]) for sc in power]))
    if rest: book.append(("Sub-systems", [(gs[sc]["drawing"]["title"], gs[sc]["sheets"]) for sc in rest]))
    book.append(("To be assigned", [("List", assign), *((gs[sc]["drawing"]["title"], gs[sc]["sheets"]) for sc in late)]))
    if cross: book.append(("Zone crossings to resolve", [("", cross)]))
    book.append(("Open findings", [("", found)]))
    total, at, starts = sum(len(s) for _, cs in book for _, s in cs), 1, []
    for part, cs in book: starts.append((part, at)); at += sum(len(s) for _, s in cs)
    front = {"Cover": R.cover(st, info, starts), "How to read": R.reading(st, info)}
    out.mkdir(parents=True, exist_ok=True)
    path = out / "wiring-manual-review.pdf"
    b = Book(path, f"{info.get('project', '')}: wiring manual, review edition", M["date"])
    page = 0
    for part, cs in book:
        b.mark(part, 0)
        for ch, sheets in cs:
            if ch: b.mark(ch, 1)
            for sh in sheets:
                page += 1
                sh = sh or front[part]
                R.restamp(sh, page, total)
                if ch and len(sheets) > 1: b.mark(f"Sheet {sh['n']}", 2)
                b.add(dict(version=1, drawing=info, sheets=[sh]))  # type: ignore[arg-type,typeddict-item,list-item]
    return path, b.close()


def export_all(st: Any, out: Path, progress: Callable[[int, int, str], None] = lambda n, N, cur: None, scopes: list[str] | None = None,
               book_name: str = "wiring-diagrams.pdf", by_key: bool = False) -> tuple[list[str], list[str]]:
    """A PDF per component and harness connector that has wires (`<out>/drawings/`) and `<out>/wiring-diagrams.pdf`: the symbol sheet, the table of contents
    (every drawing by display name with its sheet count and the book page it starts on), then the drawings in that order. Each drawing is written to disk
    and added to the book as soon as it is drawn, then dropped: memory stays at one drawing. Rendered aside and moved on success: a failure or a cancel leaves
    nothing in `out`. A drawing that cannot be drawn is logged and left out; returns (files, ids of the components that failed). Only when none could be
    drawn is it an error. progress(n, N, id) is called before each drawing."""
    stage = Path(tempfile.mkdtemp(prefix="schemagen-drawings-"))
    next_door = None if by_key else aside.start(st)        # a big overview is drawn meanwhile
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
                g: Any = _chapter(st, sc, failed) if by_key else draw(st, sc, "A3", meta(st.cfg), I.guess)
                if not by_key: where.update(I.index_of(g))
                if by_key or any(sh["wires"] or sh["flags"] for sh in g["sheets"]): count[did] = (g["drawing"]["title"], len(g["sheets"])); info = dict(g["drawing"])  # noqa: E501
            except Exception:
                userdata.log().exception("wiring diagram of %s could not be drawn", did)
                failed.append(did)
        sheets_of: I.Where = lambda d, cid, ref: where.get((d, cid, ref)) or where.get((d, cid, ""), [])  # noqa: E731
        done = 0
        for attempt in range(2):     # the contents are written first from the first pass's sheet counts; if a count changed, once more with the real ones
            if (stage / "drawings").exists(): shutil.rmtree(stage / "drawings")
            if not by_key: (stage / "drawings").mkdir()
            order = [(t, i, k) for i, (t, k) in sorted(count.items(), key=lambda x: _natural(x[0]) if x[0] != "unassigned" else ["~"])] if by_key                 else toc.order([(t, i, k) for i, (t, k) in count.items()])  # noqa: E501
            book = Book(stage / book_name, f"{info.get('project', '')}: sub-system wiring diagrams" if by_key else symbol_sheet()["drawing"].get("title", ""), meta(st.cfg)["date"])  # noqa: E501
            if by_key:
                from ..drawing import review as R
                guide: Any = dict(version=1, drawing=info, sheets=[R.reading(st, info, "Sub-system wiring diagrams: how to read them")])      # only what these chapters use  # noqa: E501
            else: guide = symbol_sheet()
            book.add(guide)
            front = _zone_front(st, info) if by_key else []   # the manual: zone map and disconnect table after the contents (1.3b)
            pages = toc.sheets(order, info, len(guide["sheets"]) + len(toc.split(order)) + sum(len(z) for _, z in front) + 1)
            book.add(dict(version=1, drawing=info, sheets=pages))   # type: ignore[arg-type,typeddict-item]
            for title, z in front: book.add(dict(version=1, drawing=info, sheets=z), title)  # type: ignore[arg-type,typeddict-item]
            kind = {sc.partition(":")[2]: sc.partition(":")[0] for sc in cs}
            actual: dict[str, tuple[str, int]] = {}
            done = 0
            for n, (_, cid, _) in enumerate(order):
                g = None  # the previous drawing is dropped before the next one is built
                progress(len(cs) + n, 2 * len(cs), cid)
                try:
                    sc = f"{kind[cid]}:{cid}"
                    g = _chapter(st, sc, failed) if by_key else draw(st, sc, "A3", meta(st.cfg), sheets_of)
                    if not by_key: export(g, stage / "drawings" / f"{stem(g['drawing']['scope'])}.pdf")
                    book.add(g, g["drawing"]["title"] if by_key else "")
                    actual[cid] = (g["drawing"]["title"], len(g["sheets"]))
                    done += 1
                except Exception:
                    userdata.log().exception("wiring diagram of %s could not be drawn", cid)
                    failed.append(cid)
            if actual == count or attempt: break
            count = actual
        if not by_key: progress(2 * len(cs), 2 * len(cs), "overview")
        if done:
            if not by_key:       # the sub-system diagrams and the overview are two exports (D143)
                from ..drawing.overview import draw as overview
                try:       # a book is not lost to an overview that cannot be drawn
                    gone = next_door.take(st, stage / "whole-project-overview.pdf") if next_door else None
                    if gone is None:
                        g = overview(st, meta(st.cfg))
                        export(g, stage / "whole-project-overview.pdf")
                        gone = lost(g)
                    failed += gone
                except Exception:
                    userdata.log().exception("the overview could not be drawn")
                    failed.append("overview")
            from ..exporters.assurance import report, to_html
            (stage / "assurance.html").write_text(to_html(report(st.L)), encoding="utf-8")     # is the wiring sound, layer by layer (D118)
        if not done: raise AppError("bad-request", "No component has wires to draw." if not failed else f"None of the {len(failed)} wiring diagrams could be drawn.")
        book.close()
        files = sorted(str(p.relative_to(stage)).replace("\\", "/") for p in stage.rglob("*") if p.is_file())
        for f in files:
            (out / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stage / f), str(out / f))
        return files, list(dict.fromkeys(failed))
    finally:
        if next_door: next_door.stop()
        shutil.rmtree(stage, ignore_errors=True)


class Job:
    """One export running in its own thread, so the request that starts it answers at once and the app stays usable. `status()` is what GET shows
    (n of N drawings done, the one being drawn, state running|done|failed|cancelled, the ids that failed); `cancel()` stops the thread within
    a moment, wherever it is (the engine is not asked to cooperate), and the staging folder is removed by the export's own `finally`."""

    def __init__(self, work: Callable[[Job], tuple[list[str], list[str]]], folder: Path):
        self.id, self.folder, self.state = uuid.uuid4().hex[:8], folder, "running"
        self.n, self.N, self.current, self.error = 0, 0, "", ""
        self.files: list[str] = []
        self.check: dict[str, Any] | None = None       # what the check of the exported drawings said (checked.py); None: an export without drawings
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
                    **(dict(folder=str(self.folder), files=self.files, check=self.check) if self.state == "done" else dict(error=self.error) if self.state == "failed" else {}))  # noqa: E501
