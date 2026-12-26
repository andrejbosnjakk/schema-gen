"""Time every export of drawings with its check, on fictional sheets of a given size: what a user waits for after a click on Export.

    python benchmarks/exports.py                          # 500 wires, seeds 1-3, with and without a Components tab, every export
    python benchmarks/exports.py --kinds manual --seeds 1 --runs 5
    python benchmarks/exports.py --project <folder>       # any project (read only; outputs go to a temp folder)

Prints seconds per sheet and export, then p50, p95 and max per export; exit 1 when a p95 is above --limit or a check says "do not use"."""
from __future__ import annotations

import argparse
import contextlib
import io
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
KINDS = ("manual", "review", "overview", "drawings", "diagram")
CODES = {"Power distribution": ("EPS", "DST"), "Avionics": ("AVI", "DSP"), "Engine": ("PRP", "ENG"), "Environmental": ("CAB", "ENV"), "Exterior lighting": ("LGT", "EXT"),  # noqa: E501
         "Interior lighting": ("LGT", "INT"), "Flight controls": ("FLT", "TRM"), "Fuel": ("FUE", "PMP")}


def sheet(folder: Path, wires: int, seed: int, components: bool) -> Path:
    """A fictional readable sheet; `components`: with a Components tab that gives every part a system, a sub-system and a zone, as a team's own sheet has."""
    from openpyxl import load_workbook
    from schemagen import synth_readable
    with contextlib.redirect_stdout(io.StringIO()): synth_readable.main(wires, seed, str(folder), clean=True)
    if components:
        p = folder / "wires.xlsx"
        wb = load_workbook(p)
        most: dict[str, dict[str, int]] = {}
        section = ""
        for r in wb.worksheets[0].iter_rows(min_row=2, values_only=True):
            if r[0] and not any(r[1:]): section = str(r[0]); continue
            for v in (r[2], r[4]):
                if v: most.setdefault(str(v), {}).setdefault(section, 0); most[str(v)][section] += 1
        ws = wb.create_sheet("Components"); ws.append(["Device", "System", "Sub-system", "Zone"])
        zones = ("NOS", "CPT", "HYC", "LUG")
        for k, (name, n) in enumerate(most.items()):
            s = max(sorted(n), key=lambda x: n[x])
            sy, su = CODES.get(s, ("GEN", "".join(c for c in s.upper() if c.isalpha())[:3] or "GEN"))
            low = name.lower()
            if any(w in low for w in ("splice", "piece", "connector")): continue        # in the harness: no sub-system of their own
            ws.append([name, sy, su, "NOS" if "engine" in low or "motor" in low else zones[1 + k % 3 % 2]])
        wb.save(p)
    return folder


def run(st, kind: str, out: Path) -> tuple[float, float, dict]:
    """(seconds in all, of which the check, the verdict)."""
    from schemagen.app import checked
    from schemagen.app import diagrams as D
    big = max(st.m.components, key=lambda c: (len(st.ctx.net.by_dev[c.raw]), c.id)).id       # the part with the most wires: the slowest single diagram
    work = {"manual": lambda to: D.export_manual(st, to), "review": lambda to: ([D.export_review(st, to)[0].name], []), "overview": lambda to: D.export_overview(st, to),  # noqa: E501
            "drawings": lambda to: D.export_all(st, to), "diagram": lambda to: (D.export_one(st, f"component:{big}", to), [])}[kind]
    mark: list[float] = []
    t = time.perf_counter()
    _, failed, v = checked.run(st, out, work, lambda s: mark.append(time.perf_counter()))
    end = time.perf_counter()
    if failed: v = dict(v, ok=False, text=f"failed: {failed[:3]}")
    return end - t, end - mark[0], v


def p95(xs: list[float]) -> float: return sorted(xs)[max(0, -(-95 * len(xs) // 100) - 1)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project"); ap.add_argument("--wires", type=int, default=500); ap.add_argument("--seeds", type=int, nargs="*", default=[1, 2, 3])
    ap.add_argument("--kinds", nargs="*", default=list(KINDS), choices=KINDS); ap.add_argument("--runs", type=int, default=1); ap.add_argument("--limit", type=float, default=30.0)  # noqa: E501
    a = ap.parse_args()
    from schemagen.app.server import State
    tmp = Path(tempfile.mkdtemp(prefix="schemagen-bench-"))
    times: dict[str, list[float]] = {k: [] for k in a.kinds}
    bad = 0
    try:
        ps = [Path(a.project)] if a.project else [sheet(tmp / f"{seed}{'c' if c else ''}", a.wires, seed, c) for seed in a.seeds for c in (True, False)]
        for p in ps:
            for k in a.kinds:
                for _ in range(a.runs):
                    st = State(p)           # a project just opened: nothing remembered from an export before
                    s, c, v = run(st, k, tmp / "out"); times[k].append(s)
                    if v["ok"] is not True: bad += 1
                    print(f"{p.name:>6} {k:9} {s:6.1f} s (check {c:4.1f}) {'' if v['ok'] is True else v['text'][:150]}", flush=True)
                    if v["ok"] is not True: print("       ", [q["at"] + ": " + q["msg"][:120] for q in v["problems"][:4]])
    finally: shutil.rmtree(tmp, ignore_errors=True)
    for k, xs in times.items(): print(f"{k:9} n={len(xs)} p50={statistics.median(xs):.1f} s  p95={p95(xs):.1f} s  max={max(xs):.1f} s")
    return int(bad > 0 or any(p95(x) > a.limit for x in times.values()))


if __name__ == "__main__": sys.exit(main())
