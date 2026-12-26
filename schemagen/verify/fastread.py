"""Reads a page's ink straight from its content stream, for the few operators a drawing uses: ten times faster than going through pdfplumber's object per
character. Anything else on a page (a scaled drawing, an image, another way to set text or colour) raises `Unknown`, and pdfread takes the slow way for that file.
tests/test_fastread.py compares the two readers. The file's structure and fonts are still pdfminer's. Imports nothing of schemagen."""
from __future__ import annotations

import re
from typing import Any


class Unknown(Exception):
    """Something on the page this reader does not know."""


TOKEN = re.compile(rb"\((?:[^()\\]|\\.)*\)|\[[^\]]*\]|/[^\s/\[\]()<>{}%]+|[^\s/\[\]()<>{}%]+|[<>{}%()\]]", re.S)
ESC = re.compile(rb"\\([0-7]{1,3}|\r\n|.)", re.S)
NAMED = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"\n": b"", b"\r": b"", b"\r\n": b""}
PAINT = {b"S": (True, False, False), b"s": (True, False, True), b"f": (False, True, False), b"F": (False, True, False), b"f*": (False, True, False), b"B": (True, True, False),
         b"B*": (True, True, False), b"b": (True, True, True), b"b*": (True, True, True)}      # stroke, fill, close first
IGNORED = {b"J", b"j", b"M", b"i", b"ri", b"BMC", b"EMC"}


def _unescape(m: re.Match[bytes]) -> bytes:
    e = m[1]
    return bytes([int(e, 8) & 255]) if e[:1].isdigit() and e[:1] < b"8" else NAMED.get(e, e)


class Font:
    """What a string of a font reads as: its text, the width of every character (for size 1); by the bytes of the string."""

    def __init__(s, f: Any) -> None:
        if f.is_vertical(): raise Unknown("vertical text")
        s.f, s.name, s.descent, s.seen = f, str(f.fontname if isinstance(f.fontname, str) else f.fontname.decode("latin-1")), f.get_descent(), {}  # type: ignore[var-annotated]

    def read(s, b: bytes) -> tuple[str, list[float]]:
        r = s.seen.get(b)
        if r is None:
            cids = list(s.f.decode(b))
            try: text = [s.f.to_unichr(c) for c in cids]
            except Exception as e: raise Unknown("a character without a name") from e
            if any(len(t) != 1 for t in text): raise Unknown("a character that reads as several")
            r = s.seen[b] = "".join(text), [s.f.char_width(c) for c in cids]
        return r


Piece = tuple[str, list[float], float, float, float, float, str]     # text, widths, x, top, bottom, size, font name (points, y down)


def page(content: bytes, H: float, font_of: Any) -> tuple[list[Piece], list[dict[str, Any]]]:
    """(texts in drawing order, painted paths: lines, then curves, then rectangles) of a content stream; H the height of the page, font_of(name) -> Font."""
    texts: list[Piece] = []
    lines: list[dict[str, Any]] = []; curves: list[dict[str, Any]] = []; rects: list[dict[str, Any]] = []
    st: list[bytes] = []
    subs: list[tuple[list[tuple[float, float]], str]] = []       # sub-paths under construction: points, operators
    ox = oy = 0.0
    lw, dash, sc, fc = 0.0, False, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    font: Any = None
    size = lead = rise = 0.0
    tx = ty = lx = ly = 0.0
    saved: list[Any] = []

    def paint(stroke: bool, fill: bool, close: bool) -> None:
        nonlocal subs
        if close and subs: subs[-1][0].append(subs[-1][0][0]); subs[-1] = (subs[-1][0], subs[-1][1] + "h")
        for pts, ops in subs:
            if len(ops) < 2: continue
            if len(ops) > 3 and ops[-2:] == "lh" and pts[-2] == pts[0]: ops = ops[:-2] + "h"; pts = pts[:-1]
            q = dict(pts=pts, w=lw, stroke=sc if stroke else None, fill=fc if fill else None, dash=dash)
            if ops in ("ml", "mlh"): q["pts"] = pts[:2]; lines.append(q)
            elif ops in ("mlllh", "mllll") and pts[0] == pts[4] and (pts[0][0] == pts[1][0] and pts[1][1] == pts[2][1] and pts[2][0] == pts[3][0] and pts[3][1] == pts[0][1]
                                                                     or pts[0][1] == pts[1][1] and pts[1][0] == pts[2][0] and pts[2][1] == pts[3][1] and pts[3][0] == pts[0][0]):
                (xa, ya), (xb, yb) = pts[0], pts[2]
                xa, xb = min(xa, xb), max(xa, xb); ya, yb = min(ya, yb), max(ya, yb)
                q["pts"] = [(xa, ya), (xb, ya), (xb, yb), (xa, yb), (xa, ya)]; q["dash"] = False; rects.append(q)
            else: curves.append(q)
        subs = []
    for t in TOKEN.findall(content):
        c = t[0]
        if 48 <= c <= 57 or c == 45 or c == 46 or c == 40 or c == 47 or c == 91: st.append(t); continue      # a number, a string, a name, an array
        if t == b"l":
            if not subs: raise Unknown("a line from nowhere")
            subs[-1][0].append((float(st[-2]) + ox, H - (float(st[-1]) + oy))); subs[-1] = (subs[-1][0], subs[-1][1] + "l")
        elif t == b"m": subs.append(([(float(st[-2]) + ox, H - (float(st[-1]) + oy))], "m"))
        elif t in PAINT: paint(*PAINT[t])
        elif t == b"c":
            if not subs: raise Unknown("a curve from nowhere")
            subs[-1][0].append((float(st[-2]) + ox, H - (float(st[-1]) + oy))); subs[-1] = (subs[-1][0], subs[-1][1] + "c")
        elif t == b"h":
            if subs: subs[-1][0].append(subs[-1][0][0]); subs[-1] = (subs[-1][0], subs[-1][1] + "h")
        elif t == b"re":
            x, y, w, h = (float(v) for v in st[-4:]); x += ox; y += oy
            subs.append(([(x, H - y), (x + w, H - y), (x + w, H - (y + h)), (x, H - (y + h)), (x, H - y)], "mlllh"))
        elif t == b"n": subs = []
        elif t == b"w": lw = float(st[-1])
        elif t == b"d": dash = st[-2][1:-1].strip() != b""
        elif t == b"RG": sc = (float(st[-3]), float(st[-2]), float(st[-1]))
        elif t == b"rg": fc = (float(st[-3]), float(st[-2]), float(st[-1]))
        elif t == b"G": sc = (float(st[-1]),) * 3
        elif t == b"g": fc = (float(st[-1]),) * 3
        elif t == b"BT": tx = ty = lx = ly = 0.0
        elif t == b"ET": pass
        elif t == b"Tf": font, size = font_of(st[-2][1:].decode("latin-1")), float(st[-1])
        elif t == b"TL": lead = float(st[-1])
        elif t == b"Tm":
            if [float(v) for v in st[-6:-2]] != [1, 0, 0, 1]: raise Unknown("turned or scaled text")
            tx = lx = float(st[-2]); ty = ly = float(st[-1])
        elif t == b"Td": lx += float(st[-2]); ly += float(st[-1]); tx, ty = lx, ly
        elif t == b"T*": ly -= lead; tx, ty = lx, ly
        elif t == b"Tj":
            b = st[-1]
            if b[:1] != b"(" or font is None: raise Unknown("a text without a string or a font")
            b = b[1:-1]
            if b"\\" in b: b = ESC.sub(_unescape, b)
            s, ws = font.read(b)
            low = H - (ty + oy + rise + font.descent * size)
            if s: texts.append((s, ws, tx + ox, low - size, low, size, font.name))
            tx += sum(ws) * size
        elif t == b"cm":
            if [float(v) for v in st[-6:-2]] != [1, 0, 0, 1]: raise Unknown("a turned or scaled drawing")
            ox += float(st[-2]); oy += float(st[-1])
        elif t == b"q": saved.append((ox, oy, lw, dash, sc, fc, font, size, lead))
        elif t == b"Q": ox, oy, lw, dash, sc, fc, font, size, lead = saved.pop()
        elif t in IGNORED: pass
        else: raise Unknown(t.decode("latin-1"))
        st.clear()
    return texts, lines + curves + rects


def pages(path: str) -> Any:
    """(width, height, texts, paths) of every page, in points."""
    from pdfminer.pdfdocument import PDFDocument
    from pdfminer.pdfinterp import PDFResourceManager
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdfparser import PDFParser
    from pdfminer.pdftypes import PDFObjRef, dict_value, stream_value
    with open(path, "rb") as fh:
        doc = PDFDocument(PDFParser(fh))
        rm, fonts = PDFResourceManager(), {}      # type: ignore[var-annotated]
        for p in PDFPage.create_pages(doc):
            x0, y0, x1, y1 = p.mediabox
            if (x0, y0) != (0, 0) or p.rotate or tuple(p.cropbox) != tuple(p.mediabox): raise Unknown("a cropped or turned page")
            specs = dict_value(p.resources.get("Font") or {})

            def font_of(name: str, specs: Any = specs) -> Font:
                ref = specs[name]
                k = ref.objid if isinstance(ref, PDFObjRef) else None
                if k is None: return Font(rm.get_font(None, dict_value(ref)))
                if k not in fonts: fonts[k] = Font(rm.get_font(k, dict_value(ref)))
                return fonts[k]
            yield (x1, y1, *page(b"\n".join(stream_value(c).get_data() for c in p.contents), y1, font_of))
