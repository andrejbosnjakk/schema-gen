"""Refresh from the sheet (D136): the open project reads its wire sheet again, or takes a newer copy of it, and says what changed. The project folder, with its
settings, zones, map positions and added sources, stays; a new sheet that cannot be read changes nothing."""
from __future__ import annotations

import datetime as _dt
import shutil
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .errors import AppError

KEPT = "previous"      # the project's folder for sheets that were replaced
FIELDS = (("name", "Name"), ("from", "From"), ("to", "To"), ("voltage", "Voltage"), ("current", "Current"), ("gauge", "Gauge"), ("length", "Length"),
          ("subsystem", "Sub-system"), ("bundle", "Bundle"), ("label", "Label"))


def sheet(cfg: Any) -> Path | None:
    """The one file the project's wires are read from; None when they come from a folder of modules."""
    p = (cfg.source or {}).get("path")
    return cfg.root / str(p) if p else None


def stamp(cfg: Any) -> dict[str, tuple[int, int]]:
    """What the files a project is read from look like on disk now (time, size): the sheet, the component files, schemagen.yml."""
    c = cfg.raw.get("components") or {}
    ps = [sheet(cfg), cfg.root / "schemagen.yml", *(cfg.root / str(c[k]) for k in ("list", "mine") if c.get(k))]
    return {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in ps if p is not None and p.is_file()}


def status(st: Any) -> dict[str, Any]:
    """{name, changed, missing, read}: whether the sheet on disk is newer than what is shown, for the Refresh button."""
    p = sheet(st.cfg)
    missing = p is not None and not p.is_file()
    return dict(name=p.name if p else st.cfg.wirelist.name, changed=not missing and stamp(st.cfg) != st.stamp, missing=missing, read=st.read_at)


def replace(st: Any, name: str, data: bytes, load: Callable[[], Any]) -> Any:
    """Puts a newer copy of the sheet in the place of the project's own and loads it. The old one goes to `previous/`; when the new one cannot be loaded the old one is
    put back as it was."""  # noqa: E501
    p = sheet(st.cfg)
    if p is None: raise AppError("bad-request", "This project does not read a single sheet, so it cannot take a new one. Import the file as a new project.")
    if Path(name).suffix.lower() != p.suffix.lower():
        raise AppError("bad-request", f"This project reads {p.name}. Choose a {p.suffix} file, or import {name} as a new project.")
    old = p.read_bytes() if p.is_file() else None
    if old == data: return None
    kept = None
    try:
        if old is not None:
            kept = p.parent / KEPT / f"{p.stem} {_dt.datetime.now():%Y-%m-%d %H%M%S}{p.suffix}"
            kept.parent.mkdir(exist_ok=True)
            shutil.copy2(p, kept)
        _write(p, data)
    except OSError as e:
        if kept: kept.unlink(missing_ok=True)
        raise AppError("import-failed", f"{p.name} could not be replaced. Is it open in another program? Close it and try again.", detail=str(e)) from None
    try: return load()
    except BaseException:
        if kept and old is not None: _write(p, old); shutil.copystat(kept, p); kept.unlink()
        else: p.unlink(missing_ok=True)
        raise


def _write(p: Path, data: bytes) -> None:
    tmp = p.with_name(p.name + ".part")
    try: tmp.write_bytes(data); tmp.replace(p)
    finally: tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------- what changed
def _wires(st: Any) -> dict[str, dict[str, Any]]:
    """The wires by label; one without a label, or with a label used twice, by its name and ends (its row number moves when a row is added above it)."""
    n = Counter(c.label for c in st.m.conductors)
    out: dict[str, dict[str, Any]] = {}
    for c in st.m.conductors:
        w = dict(id=c.id, label=c.label, name=c.name, to=st.pin_text(c.to), voltage=c.bus, current=c.current_a, gauge=c.gauge, length=c.length_m, subsystem=c.subsystem, bundle=c.bundle)  # noqa: E501
        w["from"] = st.pin_text(c.from_)
        key = c.label if c.label and n[c.label] == 1 else f"\0{c.label}|{c.name}|{w['from']}|{w['to']}"
        while key in out: key += "+"
        out[key] = w
    return out


def changes(a: Any, b: Any) -> dict[str, Any]:
    """{added, removed, changed, parts, issues}: the wires, parts and findings of the state `b` against `a`. A wire that only got another label is a change, not a
    wire gone and a wire new."""
    A, B = _wires(a), _wires(b)
    gone, new = [k for k in A if k not in B], [k for k in B if k not in A]
    pairs = [(A[k], B[k]) for k in A if k in B]
    same = lambda w: (w["name"], w["from"], w["to"])  # noqa: E731
    ends = Counter(same(A[k]) for k in gone), Counter(same(B[k]) for k in new)
    for k in list(gone):
        s = same(A[k])
        if ends[0][s] == ends[1][s] == 1:
            j = next(x for x in new if same(B[x]) == s)
            pairs.append((A[k], B[j])); gone.remove(k); new.remove(j)
    line = lambda w: {k: w[k] for k in ("id", "label", "name", "from", "to")}  # noqa: E731
    show = lambda v: "" if v is None else f"{v:g}" if isinstance(v, float) else str(v)  # noqa: E731
    ch = [dict(line(y), fields=[dict(field=t, old=show(x[f]), new=show(y[f])) for f, t in FIELDS if x[f] != y[f]]) for x, y in pairs]
    key = lambda i: (i.rule, i.message)  # noqa: E731
    ia, ib = Counter(map(key, a.issues)), Counter(map(key, b.issues))
    ca, cb = {c.id: c.name or c.id for c in a.m.components}, {c.id: c.name or c.id for c in b.m.components}
    return dict(added=[line(B[k]) for k in new], removed=[line(A[k]) for k in gone], changed=[c for c in ch if c["fields"]],
                parts=dict(added=sorted(cb[k] for k in cb.keys() - ca.keys()), removed=sorted(ca[k] for k in ca.keys() - cb.keys())),
                issues=dict(new=[k for k, i in enumerate(b.issues) if not ia[key(i)]], fixed=sum(not ib[key(i)] for i in a.issues)))
