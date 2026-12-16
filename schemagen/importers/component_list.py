"""A team's component list (an equipment database owned by someone else), read as it is: every tab, its rows matched to
the wire list's devices by name, ID code or model code. A match gives the component its ID, system and sub-system; a
near match is only reported. Nothing is written back (docs/subsystems.md, Component list)."""
from __future__ import annotations

import difflib
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from ..core.model import Model

HUBS = {"bus", "breaker", "fuse", "splice", "harness", "switch", "relay", "terminator"}  # matched by their exact name only
CODE = re.compile(r"^[A-Z0-9]{2,6}$")       # a column value that is a code, not a name ("EPS", not "Airframe")
STOP = {"for", "and", "the", "of", "in", "at", "to"}
HUB_WORDS = {"breaker", "fuse", "switch", "relay", "contactor", "connector", "splice", "bus", "busbar"}


def _cell(v: Any) -> str: return "" if v is None else str(v).strip()
def _head(v: Any) -> str: return re.sub(r"[\s_-]+", " ", _cell(v).lower()).strip()
def norm(s: str) -> str: return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
def compact(s: str) -> str: return norm(s).replace(" ", "")
def words(s: str) -> set[str]: return {w.rstrip("s") for w in norm(s).split() if len(w) > 1 and w not in STOP}


def column(h: str) -> str:
    """The field of a list header: name, ident, system, subsystem, model ("" for the rest)."""
    if h in ("component name", "name", "device", "component"): return "name"
    if h in ("system",): return "system"
    if h in ("subsystem", "sub system"): return "subsystem"
    if re.search(r"\bmodel\b|product code|part number|part no", h): return "model"
    if h == "id" or re.search(r"\bid\b", h): return "ident"
    return ""


def read(path: Path, skip: str = "") -> tuple[list[dict[str, str]], int]:
    """(rows, rows skipped) of every tab: a header row (in the first 10) with a name column; `skip` is a regex on
    'tab | system | subsystem | name | ident' for rows not to read."""
    from openpyxl import load_workbook
    rx = re.compile(skip) if skip else None
    out, skipped = [], 0
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            hr = next((i for i, r in enumerate(rows[:10]) if any(column(_head(v)) == "name" for v in r)), None)
            if hr is None: continue
            keys: list[str] = []
            for v in rows[hr]:
                k = column(_head(v)); keys.append(k if k not in keys else "")
            for r in rows[hr + 1:]:
                d = {k: _cell(v) for k, v in zip(keys, r) if k and _cell(v)}
                if not d.get("name"): continue
                d["tab"] = ws.title.strip()
                if rx and rx.search(" | ".join(d.get(k, "") for k in ("tab", "system", "subsystem", "name", "ident"))): skipped += 1; continue
                out.append(d)
    finally: wb.close()
    return out, skipped


def _keys(model: str) -> set[str]:
    """Model-code keys: the whole code and its first parts ("DLA-12-20-A" -> dla1220a, dla12); codes mixing letters and digits, or long."""
    parts = [p for p in re.split(r"[^a-z0-9]+", model.lower()) if p]
    out = {compact(model)} if len(compact(model)) >= 2 else set()
    if len(parts) >= 2: out.add(parts[0] + parts[1])
    out |= {p for p in parts[:2] if re.search(r"\d", p) and len(p) >= 3}
    return {k for k in out if (re.search(r"\d", k) and re.search(r"[a-z]", k)) or len(k) >= 6}


def _ref(ident: str) -> str:
    p = ident.split("-")
    return p[3].strip() if len(p) > 3 else ""


class Matcher:
    """Device name -> list rows."""

    def __init__(self, rows: list[dict[str, str]]):
        self.rows = rows
        self.by_key: dict[str, list[int]] = defaultdict(list)
        for i, r in enumerate(rows):
            for k in _keys(r.get("model", "")): self.by_key[k].append(i)
        idp = [r.get("ident", "").split("-", 4) for r in rows]
        self.names = [{compact(r["name"])} | ({compact(p[4])} if len(p) > 4 and p[4].strip() else set()) for r, p in zip(rows, idp)]
        self.refs = [compact(_ref(r.get("ident", ""))) for r in rows]
        self.norms = [norm(r["name"]) for r in rows]
        self.words = [words(r["name"]) for r in rows]

    def match(self, dev: str, near: bool = True) -> tuple[str, list[int], str]:
        """(exact | near | none, row indices, why); near=False: the same name only. Notes in brackets are ignored;
        "(at X)" says where, not what."""
        core = compact(re.sub(r"\s*\([^()]*\)", "", dev))
        loc = re.sub(r"\s*\((?:at|on|in)\b[^()]*\)", "", dev)
        c, toks = compact(loc), set(norm(loc).split())
        for i, ns in enumerate(self.names):
            if c in ns or core in ns: return "exact", [i], "same name"
        if not near: return "none", [], ""
        for i, ref in enumerate(self.refs):
            if ref and len(c) >= 3 and ref == c: return "exact", [i], "the name is the ID's code"
        hits = sorted({i for k, lst in self.by_key.items() if (k in c if len(k) >= 4 else k in toks) for i in lst})
        if len(hits) == 1: return "exact", hits, f"model {self.rows[hits[0]]['model']} in the name"
        if hits: return "near", hits, "the model code fits several rows"
        w, sm = words(dev), difflib.SequenceMatcher(None, "", norm(dev))  # the device's side is indexed once
        scored = []
        for i, rw in enumerate(self.words):
            if (rw - w) & HUB_WORDS: continue  # "Breaker 'CABIN FAN'" is not the cabin fan
            jac = len(w & rw) / len(w | rw) if w and rw else 0
            sm.set_seq1(self.norms[i])
            scored.append((max(jac, sm.ratio() - 0.25 if sm.real_quick_ratio() - 0.25 > max(jac, 0.3) else 0), i))
        scored.sort(reverse=True)
        best = [i for s, i in scored if s >= 0.34 and s >= scored[0][0] - 0.05][:3] if scored else []
        return ("near", best, "a similar name") if best else ("none", [], "")


def apply(m: Model, cfg: Any) -> list[str]:
    """Fill components that have no ID, system or sub-system of their own from `components.list` (schemagen.yml);
    near matches are kept in extra.component_list for the rules. Returns load warnings."""
    opts = (getattr(cfg, "raw", None) or {}).get("components") or {}
    if not opts.get("list"): return []
    path = cfg.root / str(opts["list"])
    if not path.exists(): return [f"components.list: {path} not found"]
    rows, _ = read(path, str(opts.get("skip") or ""))
    mt = Matcher(rows)
    for c in m.components:
        if c.ident or c.system or c.subsystem: continue
        how, idx, why = mt.match(c.name or c.id, near=c.kind not in HUBS)  # "Breaker 5 A EFIS" is not the EFIS
        if how == "exact":
            r = rows[idx[0]]
            c.ident = r.get("ident", "")
            for f in ("system", "subsystem"):  # a name in the list's column ("Airframe") is left to the ID's code
                if CODE.match(r.get(f, "")): setattr(c, f, r[f])
            c.extra["component_list"] = {"match": "exact", "row": f"{r['tab']}: {r['name']}", "why": why}
        elif how == "near":
            c.extra["component_list"] = {"match": "near", "candidates": [f"{rows[i]['tab']}: {rows[i]['name']} {rows[i].get('ident', '')}".strip() for i in idx]}
    return []
