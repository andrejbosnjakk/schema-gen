"""Exports of a big sheet (D138): the overview from the second process is the same file, and no way of losing that process loses the overview."""
from __future__ import annotations

import contextlib
import io
import time

import pytest

from schemagen import synth_readable
from schemagen.app import aside, checked, diagrams as D
from schemagen.app.server import State
from schemagen.drawing import engine, overview
from schemagen.verify import check_drawings


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    d = tmp_path_factory.mktemp("big")
    with contextlib.redirect_stdout(io.StringIO()): synth_readable.main(180, 1, str(d), clean=True)
    return d


def test_the_overview_drawn_next_door_is_the_same_file_and_is_checked(big, tmp_path, monkeypatch):
    st = State(big)
    monkeypatch.setattr(aside, "_cores", lambda: 2)
    a = aside.start(st)
    assert a is not None
    try: assert a.take(st, tmp_path / "whole-project-overview.pdf") == []
    finally: a.stop()
    assert not a.folder.exists()
    engine.export(overview.draw(st, engine.meta(st.cfg)), tmp_path / "here.pdf")
    assert (tmp_path / "whole-project-overview.pdf").read_bytes() == (tmp_path / "here.pdf").read_bytes()
    assert aside.checked(st, tmp_path / "whole-project-overview.pdf") is not None
    (tmp_path / "here.pdf").write_bytes(b"%PDF another file")
    assert aside.checked(st, tmp_path / "here.pdf") is None            # what was said of one file is not said of another


def test_an_overview_that_does_not_come_is_drawn_here(big, tmp_path, monkeypatch):
    st = State(big)
    monkeypatch.setattr(aside, "_cores", lambda: 2)
    st.stamp = {**st.stamp, "x": (1, 1)}                               # the second process reads other files than the app did
    a = aside.start(st)
    assert a is not None and a.take(st, tmp_path / "o.pdf") is None and a.proc.returncode == 3
    a.stop()
    monkeypatch.setattr(aside.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))
    st = State(big)
    files, failed = D.export_all(st, tmp_path / "out", scopes=[f"component:{st.m.components[0].id}"])
    assert not failed and "whole-project-overview.pdf" in files
    (tmp_path / "ov").mkdir(); (tmp_path / "out" / "whole-project-overview.pdf").rename(tmp_path / "ov" / "whole-project-overview.pdf")
    assert check_drawings(big, tmp_path / "ov")["ok"]


def test_a_cancelled_export_ends_the_second_process(big, tmp_path, monkeypatch):
    st, kept = State(big), []
    monkeypatch.setattr(aside, "_cores", lambda: 2)
    start = aside.start
    monkeypatch.setattr(aside, "start", lambda s: kept.append(start(s)) or kept[-1])
    job = D.Job(lambda j: D.export_all(st, tmp_path, j.progress), tmp_path)
    while not kept: time.sleep(0.01)
    job.cancel(); job.thread.join(timeout=30)
    assert job.state == "cancelled" and kept[0].proc.poll() is not None and not kept[0].folder.exists()


def test_the_second_pass_of_a_chapter_keeps_the_cut(big):
    """The remembered cut into sheets gives the drawing that cutting again would."""
    st = State(big)
    for sc in D.manual_scopes(st):
        one = engine.draw(st, sc, "A3", engine.meta(st.cfg), engine.I.guess)
        two = engine.draw(st, sc, "A3", engine.meta(st.cfg), engine.I.guess)
        assert one == two


@pytest.mark.slow
def test_no_two_wires_on_one_line_in_a_big_overview(big, tmp_path):
    st = State(big)
    _, _, v = checked.run(st, tmp_path / "out", lambda to: D.export_overview(st, to))
    assert v["ok"] is True, v


@pytest.mark.slow
def test_the_drawings_of_a_big_sheet_with_a_component_list_match_it(tmp_path):
    """Sub-systems with a bus, shared battery terminals, long names: the sheets on which wires ran back through a battery (D138)."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from benchmarks.exports import sheet
    d = tmp_path / "p"; d.mkdir()
    st = State(sheet(d, 500, 2, True))
    for work in (lambda to: D.export_manual(st, to), lambda to: D.export_all(st, to)):
        _, failed, v = checked.run(st, tmp_path / "out", work)
        assert not failed and v["ok"] is True, v
