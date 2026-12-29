"""`schemagen draw`: harness drawings (per harness connector, split when wide), interface drawings for every
conductor no harness drawing reaches, cut lists, test sheets, checks, the coverage report and the index page."""
import json
import sys

from ..importers.cards import Cards
from ..core.config import load_config
from ..core.load import measured_lengths
from ..renderers.harness import build_set
from ..renderers.wirenet import Net
from ..exporters.documents import add_footnotes, write_checks, write_continuity, write_cutlist, write_index, write_yaml
from ..renderers.project import Project
from ..renderers import interface
from ..renderers.wireviz import render_many


def read_lengths(path):
    """Optional lengths.csv with columns label,length_m (0.2 helper)."""
    import csv
    if not path.exists(): return {}
    with open(path, encoding="utf-8") as fh:
        return {r["label"].strip(): float(r["length_m"]) for r in csv.DictReader(fh) if r.get("length_m")}


def coverage(pr, drawings):
    """{total, covered, uncovered: [labels], drawings: {name: [labels]}} from what the drawings hold."""
    per = {d.harness: sorted({w["label"] for w, *_ in d.ends}) for d in drawings}
    ids = {w["_i"] for d in drawings for w, *_ in d.ends}
    unc = [w["label"] for w in pr.wires if w["_i"] not in ids]
    return dict(total=len(pr.wires), covered=len(ids), uncovered=unc, drawings=per)


def draw_scope(config, scope, sheet="A3", output=None):
    """One drawing of a scope with the built-in engine (docs/drawing-model.md); WireViz is not needed. Returns the exit code."""
    from pathlib import Path
    from ..app.server import State
    from ..drawing import checks
    from ..drawing.engine import draw as render, export, meta, stem
    st = State(config)
    if scope == "overview":      # one sheet of the size the content needs (drawing/overview.py); --sheet does not apply
        from ..drawing.overview import draw as overview
        g = overview(st, meta(st.cfg))
    else: g = render(st, scope, sheet, meta(st.cfg))
    out = Path(output) if output else st.cfg.out / (stem(scope) + ".pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    files = export(g, out)
    r = checks.report(g)
    print(f"{scope}: {len(g['sheets'])} sheet(s) {g['sheets'][0]['size']}{' mm' if scope == 'overview' else ''},{r['crossings']['total']} crossing(s), {len(r['findings'])} layout finding(s)")  # noqa: E501
    for f in files: print(f"wrote {f}")
    return 0


def draw_manual(config, output=None):
    """The wiring manual (D120): a drawing per sub-system, one bookmarked PDF. Returns the exit code."""
    import time
    from pathlib import Path
    from ..app.diagrams import export_manual, manual_scopes
    from ..app.server import State
    st = State(config)
    out = Path(output) if output else st.cfg.out
    t = time.perf_counter()
    files, failed = export_manual(st, out, lambda n, N, cur: print(f'{n}/{N} {cur}', file=sys.stderr) if not n % 10 else None)
    import re
    pages = max(map(int, re.findall(rb"/Count (\d+)", (out / "subsystem-wiring-diagrams.pdf").read_bytes())), default=0)  # the page tree (an outline counts less)
    print(f"wiring manual: {len(manual_scopes(st))} sub-system drawing(s), {pages} pages, {time.perf_counter() - t:.0f} s -> {out / 'subsystem-wiring-diagrams.pdf'}")  # noqa: E501
    for f in failed: print("could not be drawn:", f, file=sys.stderr)
    return 1 if failed or _faults(st) else 0


def draw_review(config, output=None):
    """The review edition of the wiring manual (1.3d): <out>/wiring-manual-review.pdf. Returns the exit code."""
    import time
    from pathlib import Path
    from ..app.diagrams import export_review
    from ..app.server import State
    st = State(config)
    t = time.perf_counter()
    failed: list[str] = []
    p, pages = export_review(st, Path(output) if output else st.cfg.out, lambda n, N, cur: print(f'{n}/{N} {cur}', file=sys.stderr) if not n % 10 else None, failed)
    print(f"wiring manual, review edition: {pages} pages, {time.perf_counter() - t:.0f} s -> {p}")
    for f in failed: print("could not be drawn:", f, file=sys.stderr)
    return 1 if failed or _faults(st) else 0


def _faults(st):
    """Checks every sheet of the manual for wires drawn on top of each other, through a part or off the sheet (D132); prints them, 1 when there are any."""
    from ..app.diagrams import manual_scopes
    from ..drawing import checks
    from ..app.diagrams import subsystem
    bad = [(sc, f) for sc in manual_scopes(st) for f in checks.wrong(subsystem(st, sc))]
    for sc, f in bad: print(f"DO NOT USE {sc} sheet {f['sheet']}: {f['msg']}", file=sys.stderr)
    print(f"sheets drawn wrong: {len({(sc, f['sheet']) for sc, f in bad})}")
    return 1 if bad else 0


def draw(cfg_path, harnesses=(), all_=False, no_render=False, out=None, split=None, interfaces=True):
    from pathlib import Path
    cfg = load_config(cfg_path)
    if out: cfg.out = Path(out)
    cfg.out.mkdir(parents=True, exist_ok=True)
    pr = Project(cfg)
    for w in pr.warnings: print("warning:", w, file=sys.stderr)
    targets = list(pr.dsp.HARNESS) if all_ else (list(harnesses) or cfg.default_harnesses or list(pr.dsp.HARNESS))
    net, cards, lengths = Net(pr), Cards(cfg.cards, cfg.cardmap), measured_lengths(cfg)
    sets, rendered = [], []
    for H in targets:
        full, parts = build_set(pr, net, cards, H, lengths, split or cfg.split.get(H, cfg.split_default))
        for d in parts:
            write_yaml(cfg.out / f"{d.harness}.yml", d.doc); rendered.append(d)
        write_cutlist(pr, cfg.out / f"{H}_cutlist.csv", full, lengths)
        write_continuity(pr, net, cfg.out / f"{H}_continuity.csv", full)
        write_checks(cfg.out / f"{H}_checks.txt", full)
        sets.append((full, parts))
        print(f"{H}: {len(full.ends)} wires, drawings: {', '.join(d.harness for d in parts)}, {len(full.checks)} check finding(s)")
    if interfaces:
        covered: dict[int, list[str]] = {}
        for d in rendered:
            for w, *_ in d.ends: covered.setdefault(w["_i"], []).append(d.harness)
        ifs = interface.build_all(pr, net, cards, covered)
        for d in ifs:
            write_yaml(cfg.out / f"{d.harness}.yml", d.doc); rendered.append(d); sets.append((d, [d]))
        if ifs: print(f"interface drawings: {len(ifs)} for {len(pr.wires) - len(covered)} wires outside the harness drawings "
                      f"(each item with all its wires)")
    if not no_render:
        render_many([cfg.out / f"{d.harness}.yml" for d in rendered], cfg.out)
        for d in rendered: add_footnotes(cfg.out / f"{d.harness}.html", d)
    cov = coverage(pr, rendered)
    (cfg.out / "coverage.json").write_text(json.dumps(cov, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (cfg.out / "coverage.txt").write_text(
        f"{cov['covered']} of {cov['total']} conductors in a drawing ({100 * cov['covered'] / max(cov['total'], 1):.1f} %)\n"
        + "".join(f"not drawn: {x}\n" for x in cov["uncovered"]), encoding="utf-8")
    write_index(pr, cfg.out, sets)
    print(f"coverage: {cov['covered']}/{cov['total']} conductors in a drawing")
    print(f"output in {cfg.out}")
    return sets
