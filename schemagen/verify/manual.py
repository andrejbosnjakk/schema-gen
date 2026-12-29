"""The wiring manual's books, `subsystem-wiring-diagrams.pdf` and the review edition: each is cut into its chapters by the title blocks, and every chapter is checked like a
drawing of its own (check.check_drawing), so a book is judged by its own pages, not by the PDFs beside it. Then the book as a whole: a chapter per sub-system,
every wire of the list in a chapter and in the one of its sub-system, contents and page numbers right. Nothing of the engine."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import expect as X
from .brief import SCOPE, Brief
from .check import Drawing
from .parse import split_label, title_fields
from .pdfread import Sheet, read
from .toc import entries

BOOKS = ("subsystem-wiring-diagrams.pdf", "wiring-manual-review.pdf")


def chapters(path: Path, ex: X.Expected) -> tuple[dict[str, Drawing], list[tuple[int, Sheet]], list[dict[str, Any]]]:
    """The chapters of a book as drawings (by `subsystem-<key>`, as the flags name them), its other pages with their page numbers, and what is wrong with the cut."""
    out: list[dict[str, Any]] = []
    by: dict[str, list[Sheet]] = {}
    front: list[tuple[int, Sheet]] = []
    last = ""
    for k, pg in enumerate(read(path), 1):
        scope = title_fields(pg).get("scope", "")
        if not scope.startswith(("subsystem:", SCOPE)):
            front.append((k, pg)); last = ""
            continue
        if scope in by and scope != last: out.append(_f("book", path, f"page {k} belongs to {scope}, whose chapter ended before", k))
        by.setdefault(scope, []).append(pg)
        last = scope
    ds: dict[str, Drawing] = {}
    for scope, pages in by.items():
        stem = scope.replace(":", "-", 1)
        at = [pg.n for pg in pages]
        for n, pg in enumerate(pages, 1): pg.n = n          # sheets of a chapter are counted from 1
        d = ds[stem] = Brief(path, ex, pages, f"{path.stem}/{stem}") if scope.startswith(SCOPE) else Drawing(path, ex, pages, f"{path.stem}/{stem}")
        d.book_pages = at
    return ds, front, out


def _f(kind: str, path: Path, msg: str, page: int | None = None) -> dict[str, Any]: return dict(kind=kind, drawing=path.stem, sheet=page, msg=msg)


def complete(ex: X.Expected, ds: dict[str, Drawing], name: str) -> list[dict[str, Any]]:
    """A set of chapters holds one per sub-system, every wire of the list, and every wire of a sub-system in that sub-system's chapter."""
    out: list[dict[str, Any]] = []
    add = lambda msg, **kw: out.append(dict(kind="book", drawing=name, sheet=None, msg=msg, **kw))  # noqa: E731
    held = {d.scope.partition(":")[2]: set(d.recs) | d.table_labels for d in ds.values()}
    for k in sorted(set(ex.chapters) - set(held)): add(f"no chapter for sub-system {k}")
    for k in sorted(set(held) - set(ex.chapters)): add(f"a chapter for {k}, which is no sub-system of the wire list")
    drawn = {lab for d in ds.values() for lab in d.recs}
    for c in ex.conds:
        own = ex.ctx.m.conductors[c.i].owner
        if c.label not in drawn: add(f"wire {c.label} is drawn in no chapter", conductor=c.id)
        elif own in held and c.label not in held[own]: add(f"wire {c.label} is not in the chapter of its sub-system {own}", conductor=c.id)
    return out


def check_book(path: Path, ex: X.Expected, ds: dict[str, Drawing], front: list[tuple[int, Sheet]]) -> list[dict[str, Any]]:
    """The book around its chapters: completeness, page numbers, contents, and no page with wires that belongs to no chapter."""
    out = complete(ex, ds, path.stem)
    total = len(front) + sum(len(d.pages) for d in ds.values())
    for k, pg in front:
        if any(split_label(r.s) and r.s.split()[0] in ex.labels and re.search(r" AWG | mm", r.s) and any(abs(r.bot - y) < 2 for w in pg.wires for _, y in w.pts) for r in pg.runs):
            out.append(_f("unread", path, "a page with wires that belongs to no chapter: not checked", k))
    review = any("PAGE" in cap for _, pg in front for cap in [title_fields(pg).get("page_caption", "")])
    pages = {k: pg for k, pg in front} | {k: pg for d in ds.values() for k, pg in zip(d.book_pages, d.pages)}
    if review:
        for k, pg in sorted(pages.items()):
            t = title_fields(pg).get("page", "")
            if t != f"{k} of {total}": out.append(_f("title", path, f"title block says page '{t}' on page {k} of {total}", k))
    start = {d.scope.partition(":")[2]: (d.book_pages[0], len(d.pages), d) for d in ds.values()}
    if review: return out + _cover(path, front, pages)
    es, nums = entries([pages[k] for k in sorted(pages)])
    if not nums: return [*out, _f("toc", path, "the book has no table of contents")]
    seen = set()
    for e in es:
        key = e.ident or next((k for k in start if re.search(rf"\b{re.escape(k)}\b", e.name)), "")
        if key not in start: out.append(_f("toc", path, f"contents entry '{e.name}' names no chapter of the book", e.at)); continue
        seen.add(key)
        page, n, d = start[key]
        if (e.page, e.sheets) != (page, n): out.append(_f("toc", path, f"contents say {key} has {e.sheets} sheets from page {e.page}, it has {n} from page {page}", e.at))
        if e.name != d.sheets[0].title.get("title"): out.append(_f("toc", path, f"contents name '{e.name}' is not the chapter's title '{d.sheets[0].title.get('title')}'", e.at))
    out += [_f("toc", path, f"{k} is not in the contents") for k in sorted(set(start) - seen)]
    return out


def _cover(path: Path, front: list[tuple[int, Sheet]], pages: dict[int, Sheet]) -> list[dict[str, Any]]:
    """The review edition's contents are on its cover: each part starts on the page it names (the first sheet of something, titled so when it has one page kind)."""
    out: list[dict[str, Any]] = []
    cap = next(((k, r) for k, pg in front for r in pg.runs if r.s == "CONTENTS"), None)
    if cap is None: return [_f("toc", path, "the review edition has no contents on its cover")]
    k0, c = cap
    rows: dict[int, list[Any]] = {}
    for r in pages[k0].runs:
        if r.top > c.bot and r.x0 < c.x0 + 162 and r.top < pages[k0].h * 0.8: rows.setdefault(round(r.cy), []).append(r)
    at = [(" ".join(r.s for r in rs[:-1]), int(rs[-1].s)) for rs in (sorted(v, key=lambda r: r.x0) for v in rows.values()) if len(rs) > 1 and rs[-1].s.isdigit()]
    if not at: return [_f("toc", path, "the contents on the cover list nothing", k0)]
    for name, p in at:
        t = title_fields(pages[p]) if p in pages else {}
        first = t.get("sheet", "").startswith("1 of")
        chapter = t.get("scope", "").startswith(("subsystem:", SCOPE))
        if not first or chapter != (name in ("Power distribution", "Sub-systems")): out.append(_f("toc", path, f"the cover says '{name}' starts on page {p}, which is not its first page", k0))
    if [p for _, p in at] != sorted({p for _, p in at}): out.append(_f("toc", path, "the pages on the cover are not in order", k0))
    return out
