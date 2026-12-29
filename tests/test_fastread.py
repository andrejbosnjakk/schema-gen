"""The verifier's own page reader (D138) reads what pdfplumber reads, and a PDF it does not know goes to pdfplumber."""
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from schemagen.app import diagrams as D
from schemagen.app.server import State
from schemagen.verify import fastread, pdfread

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("n", "w", "h", "runs", "wires", "segs", "dashed", "dots", "outlines", "boxes")


@pytest.mark.parametrize("name", ["demo", pytest.param("aircraft", marks=pytest.mark.slow)])
def test_both_readers_see_the_same_page(tmp_path, name):
    st = State(ROOT / "examples" / name)
    D.export_manual(st, tmp_path); D.export_overview(st, tmp_path)
    for p in [tmp_path / "subsystem-wiring-diagrams.pdf", tmp_path / "whole-project-overview.pdf"]:
        assert list(fastread.pages(str(p)))           # it was the fast one that read it
        a, b = pdfread.read(p), pdfread.read_slow(p)
        assert len(a) == len(b)
        for x, y in zip(a, b):
            for f in FIELDS: assert getattr(x, f) == getattr(y, f), (p.name, x.n, f)


def test_a_foreign_pdf_is_read_by_pdfplumber(tmp_path):
    p = tmp_path / "x.pdf"
    c = Canvas(str(p)); c.setFont("Helvetica", 12); c.rotate(10); c.drawString(100, 100, "hello"); c.showPage(); c.save()
    with pytest.raises(fastread.Unknown): list(fastread.pages(str(p)))
    assert len(pdfread.read(p)) == 1
