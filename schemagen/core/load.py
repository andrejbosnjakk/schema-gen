"""Load a project folder into the typed Model: pick the importer, read parts, labels and names, build, validate."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..importers.display import DefaultDisplay
from ..importers import parts as parts_in
from ..importers import readable as readable_in
from ..importers import rows as rows_in
from ..importers import table as table_in
from ..importers import wireviz as wireviz_in
from ..importers.records import ModelError, Problem
from . import changes
from .build import Inputs, build
from .config import Config, load_config
from .model import Model


@dataclass
class Loaded:
    cfg: Config
    model: Model
    naming: Any                      # the project's display module (or the default display)
    display: dict[str, str] = field(default_factory=dict)
    protection_raw: list[Any] = field(default_factory=list)  # P entries as given (module tuples or dicts), for display.set_protection
    warnings: list[str] = field(default_factory=list)
    records: list[Any] = field(default_factory=list)  # wire Records (input order, same as model.conductors)
    inputs: Any = None                                 # the build Inputs, to rebuild with edited records

    def rebuild(self, records: list[Any]) -> Model:
        """The model for edited wire records (same parts, labels, names and tables)."""
        import dataclasses
        m, _, problems = build(self.cfg, self.naming, dataclasses.replace(self.inputs, rows=records))
        if problems: raise ModelError(problems)
        m._import = self.model._import
        return m


def naming_for(cfg: Config) -> Any:
    wl = cfg.wirelist
    if (wl / "display.py").exists():
        import sys
        if str(wl) not in sys.path: sys.path.insert(0, str(wl))
        return rows_in.module(wl / "display.py", "display")
    return DefaultDisplay(cfg)


def ledger_path(cfg: Config) -> Path:
    return cfg.root / str(cfg.raw.get("ledger", "label_ledger.json"))


def load(cfg: Config | str | Path, apply_changes: bool = True) -> Loaded:
    """Read and validate a project. Raises ModelError (file, row, column for every problem)."""
    if not isinstance(cfg, Config): cfg = load_config(cfg)
    naming = naming_for(cfg)
    wl = cfg.wirelist
    names_mod = rows_in.module(wl / "names.py", "names") if (wl / "names.py").exists() else None
    names: dict[str, str] = dict(getattr(names_mod, "NAMES", {}))
    src = cfg.source
    if src and str(src.get("path", "")).lower().endswith(".json"):
        doc = json.loads((cfg.root / src["path"]).read_text(encoding="utf-8"))
        if isinstance(doc, dict) and "conductors" in doc:  # a full model export: lossless by construction
            m = Model.model_validate(doc)
            naming.set_protection([])
            return Loaded(cfg, m, naming, {c.raw: c.name for c in m.components})
    if src and str(src.get("path", "")).lower().endswith((".yml", ".yaml")): t = wireviz_in.read(cfg.root / src["path"])
    elif src and (src.get("format") == "readable" or (src.get("format") is None and readable_in.detect(cfg.root / src["path"]))):
        t = readable_in.read(cfg, src)
        naming = naming_for(cfg)  # the importer registered its harness connectors in cfg
    elif src: t = table_in.read(cfg.root, src)
    else: t = rows_in.read(wl, cfg.tables)
    sets = changes.load_all(cfg.root) if apply_changes else []
    warnings: list[str] = t.warnings + changes.apply(t.rows, sets)
    changes.apply_components(t.components, t.protection, sets)
    problems: list[Problem] = []
    parts = parts_in.from_cards(cfg.cards, warnings, problems)
    sheet = parts_in.from_sheet(t.parts, problems) if t.parts else []
    if sheet:
        ids = {p.id for p in sheet}
        parts = [p for p in parts if p.id not in ids] + sheet
    lf = wl / "labels.json"
    labels = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else {}
    lp = ledger_path(cfg)
    ledger = json.loads(lp.read_text(encoding="utf-8")).get("entries", []) if lp.exists() else []
    display = dict(t.display)
    for r in t.components:  # Components sheet names stand in for DISPLAY when the source is a table
        if r.data.get("device") and r.data.get("name"): display.setdefault(str(r.data["device"]), str(r.data["name"]))
    prot_raw = t.protection_raw if t.protection_raw is not None else [dict(r.data) for r in t.protection]  # hooks get what was written
    naming.set_protection(prot_raw)
    inp = Inputs(rows=t.rows, protection=t.protection, decisions=t.decisions, open_items=t.open_items, components=t.components,
                 connectors=t.connectors, labels_sheet=t.labels, parts=parts, labels=labels, names=names, display=display, ledger=ledger)
    m, w, p = build(cfg, naming, inp)
    problems += p
    if problems: raise ModelError(problems)
    m._import = t.findings + [dict(rule="import-note", message=x, fix="", title="") for x in warnings + w]      # shown with the other findings: nobody reads a log
    return Loaded(cfg, m, naming, display, prot_raw, warnings + w, t.rows, inp)


_DIGESTS: dict[Any, tuple[str, str]] = {}  # source_digest results by file stats: every drawing's title block asks, the file does not change meanwhile


def source_digest(cfg: Config) -> tuple[str, str]:
    """(name, sha256) of what the wire list is read from: the source spreadsheet or file, else the wirelist folder's files (name and bytes, in path order)."""
    import hashlib
    src = cfg.source
    one = bool(src and src.get("path"))
    files = [cfg.root / str(src["path"])] if one else sorted(p for p in cfg.wirelist.rglob("*") if p.is_file() and p.suffix in (".py", ".json", ".yml", ".csv", ".xlsx"))  # noqa: E501
    key = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in files)
    if key not in _DIGESTS:
        h = hashlib.sha256()
        for p in files:
            if not one: h.update(p.name.encode())
            h.update(p.read_bytes())
        _DIGESTS[key] = files[0].name if one else cfg.wirelist.name, h.hexdigest()
    return _DIGESTS[key]


def measured_lengths(cfg: Config) -> dict[str, float]:
    """lengths.csv (label,length_m): measured lengths."""
    import csv
    p = cfg.lengths_path
    if not p.exists(): return {}
    with open(p, encoding="utf-8") as fh:
        return {r["label"].strip(): float(r["length_m"]) for r in csv.DictReader(fh) if r.get("length_m")}
