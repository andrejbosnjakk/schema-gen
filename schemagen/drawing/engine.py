"""The entry point of the drawing engine: `draw(st, scope, size, meta)` turns a scope into finished geometry (scene -> layout -> routing
-> sheet furniture) and `export(geometry, path)` writes it as SVG (one file per sheet when there are several) or PDF."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import hub as H
from . import index as I
from . import layout as L
from . import power as P
from . import symbols as S
from . import table as T
from . import zones as Z
from .geometry import SHEETS, Geometry
from .scope import scene
from .style import SIZE, areas, wrap_all


def draw(st: Any, scope: Any, size: str = "A3", meta: dict[str, str] | None = None, where: I.Where | None = None) -> Geometry:
    """The drawing of `scope` ("component:VCU", ...) on A3 or A4 landscape sheets. meta: revision, date, drawn_by, source (never the wall clock).
    where: the sheets of other drawings that show a conductor (index.py); without it a flag names the drawing but not the sheet."""
    sc: Any = scene(st, scope)
    I.annotate(sc, where or (lambda d, c, r: []))
    meta = dict(meta or {})
    flat = where or (lambda d, c, r: [])
    if P.applies(st, sc): pages = P.pages(st, sc, size, _plan(st, sc, size))     # a power distribution: a bus per sheet (D126)
    elif H.is_hub(sc): pages = H.pages(sc, size, flat)
    elif sc["scope"]["kind"] in ("component", "harness"): pages = L.one_page(sc, size) or H.pages(sc, size, flat)      # a net of wires on one sheet, else a strip
    else: pages = L.paginate(sc, size, _plan(st, sc, size))  # type: ignore[arg-type]
    info: dict[str, str] = dict(title=sc["title"], scope=sc["scope"]["text"], project=sc["project"], revision=meta.get("revision", ""), date=meta.get("date", ""),
                drawn_by=meta.get("drawn_by", ""), source=meta.get("source", ""))
    ah = areas(size)["area"][3]
    parts_note = []
    if areas(size)["notes"][2] and len(sc["scope"]["ids"]) > 1 and len(wrap_all(info["scope"], S.SCOPE_W, SIZE)) > 2:      # too many parts for the title block's cell  # noqa: E501
        parts_note = ["Parts: " + ", ".join(sc["scope"]["ids"]) + ";"]
        known = len(wrap_all(parts_note[0], areas(size)["notes"][2] - 3, SIZE)) <= S.NOTE_LINES
        info["scope"] = f"{sc['scope']['kind']} of {len(sc['scope']['ids'])} parts" + (", see the notes" if known else "")
    hub = bool(pages[0].get("hub")) if pages else False
    zoned = sc["scope"]["kind"] == "subsystem" and any(c.key for c in st.m.components)
    seen: set[str] = set()
    owned: list[list[Any]] = []
    for pg in pages:
        rs = [r for r in T.rows(pg) if r["id"] not in seen]      # a wire is listed once: under the first sheet that draws it
        seen |= {r["id"] for r in rs}
        owned.append(rs)
    cols = T.columns([r for rs in owned for r in rs], size)
    placed: list[tuple[Any, Any, list[Any], bool]] = []     # (page, its layout, its table rows, whether the table fits under the drawing)
    for pg, rs in zip(pages, owned):
        th = 0.0 if hub or not rs else T.height(rs, cols)        # a strip drawing's table follows its strips
        sh = L.place(pg, size, None, 1, th)      # the natural height `h` does not depend on the room kept for the table: one layout when the table fits
        fits = bool(th) and sh["h"] + th <= ah
        placed.append((pg, sh if fits or not th else L.place(pg, size, None, 1, 0.0), rs, fits))
    tabs, under = T.flow([(n, rs) for n, (_, _, rs, fits) in enumerate(placed, 1) if not fits and rs], size, cols, ah - placed[-1][1]["h"] if hub else 0.0)
    of = len(pages) + len(tabs) - under
    at: dict[int, int] = {n: n for n, p in enumerate(placed, 1) if p[3]}     # sheet -> the sheet its wires' table is on
    for k, (_, shown) in enumerate(tabs):
        for n in shown: at.setdefault(n, len(pages) if under and not k else len(pages) + 1 + k - under)
    sheets: list[Any] = []
    for n, (pg, sh, rs, fits) in enumerate(placed, 1):
        kinds = list(dict.fromkeys([s["kind"] for s in sh["symbols"]] + (["spare"] if any(p["spare"] for it in pg["items"] for b in it["blocks"] for p in b["pins"]) else [])  # noqa: E501
                                   + [f["kind"] for f in sh["flags"]]))
        rules, texts = T.inline(rs, size, cols) if fits else T.draw(tabs[0][0], size, areas(size)["area"][1] + sh["h"] + T.GAP, cols) if under and n == len(pages) else ([], [])  # noqa: E501
        sheet: dict[str, Any] = dict(n=n, of=of, size=size, w_mm=SHEETS[size][0], h_mm=SHEETS[size][1], grid_mm=5.0, symbols=sh["symbols"], wires=sh["wires"],  # noqa: E501
                                     texts=sh["texts"] + texts, flags=sh["flags"], rules=rules, table=dict(sheet=at.get(n), rows=T.row_data(rs)))
        where_t = ("under the drawing" if at[n] == n else f"on sheet {at[n]}") if n in at else "the wires drawn here are listed on the sheets before"
        zn = Z.overlay(st, sheet, size) if zoned else ""     # the wiring manual: zone boundaries through the disconnects (D125)
        sheet.update(S.furniture(info, size, n, of, kinds, parts_note + L.notes(pg, sh, where_t) + ([zn] if zn else [])))
        sheets.append(sheet)
    for k, (lines, shown) in enumerate(tabs[under:]):
        n = len(pages) + 1 + k
        rules, texts = T.draw(lines, size, areas(size)["area"][1], cols)
        sheet = dict(n=n, of=of, size=size, w_mm=SHEETS[size][0], h_mm=SHEETS[size][1], grid_mm=5.0, symbols=[], wires=[], texts=texts, flags=[], rules=rules,
                     table=dict(sheet=n, rows=[]))
        sheet.update(S.furniture(info, size, n, of, [], [*parts_note, "Wire table of sheet " + ", ".join(map(str, shown)) + "."]))
        sheets.append(sheet)
    return dict(version=1, drawing=info, sheets=sheets)  # type: ignore[return-value,typeddict-item]


def _plan(st: Any, sc: Any, size: str) -> dict[str, Any]:
    """Where the cut of this drawing into sheets is remembered, until the project is loaded again."""
    memo: tuple[Any, dict[Any, dict[str, Any]]] | None = getattr(st, "_plans", None)
    if memo is None or memo[0] is not st.m: memo = st._plans = (st.m, {})
    return memo[1].setdefault((sc["scope"]["text"], size), {})


def stem(scope: str) -> str:
    """The file name (without extension) of the drawing of `scope`: `component:ECU` -> `component-ECU`."""
    return re.sub(r'[\\/*?"<>|]', "-", scope.replace(":", "-").replace("~", "_").replace(",", "+"))  # a sub-system name may hold any of these


def meta(source: Any) -> dict[str, str]:
    """The title block data every drawing of the CLI and the app carries. `source` is the project's Config: the title block then names the wire list's
    source file with the start of its sha256 (`#1a2b3c4d name.xlsx`); the revision is `revision:` of schemagen.yml, else that short hash; the date is `date:`
    of schemagen.yml, else the modification date of the source file (never the wall clock, so the same input draws the same bytes). A plain string is shown
    as given, with revision and date blank."""
    if isinstance(source, str): return dict(date="", drawn_by="schemagen", source=source)
    import datetime
    from ..core.load import source_digest
    name, sha = source_digest(source)
    f = source.root / str((source.source or {}).get("path", "")) if (source.source or {}).get("path") else source.wirelist
    day = str(source.raw.get("date") or datetime.date.fromtimestamp(max([f.stat().st_mtime] + [p.stat().st_mtime for p in f.rglob("*") if p.is_file()]) if f.is_dir() else f.stat().st_mtime))  # noqa: E501
    return dict(revision=str(source.raw.get("revision") or sha[:8]), date=day, drawn_by="schemagen", source=f"#{sha[:8]} {name}")


def export(geometry: Geometry, path: str | Path) -> list[Path]:
    """Writes the drawing: .pdf (one file, a page per sheet) or .svg (`name.svg`, or `name-1.svg`, `name-2.svg` ... for several sheets)."""
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        from .render_pdf import pdf
        pdf(geometry, p)
        return [p]
    if p.suffix.lower() != ".svg": raise ValueError(f"unknown drawing format {p.suffix!r}: use .svg or .pdf")
    from .render_svg import svg
    n = len(geometry["sheets"])
    out = [p if n == 1 else p.with_name(f"{p.stem}-{i}{p.suffix}") for i in range(1, n + 1)]
    for i, q in enumerate(out): q.write_text(svg(geometry, i, embed_font=True), encoding="utf8", newline="\n")
    return out
