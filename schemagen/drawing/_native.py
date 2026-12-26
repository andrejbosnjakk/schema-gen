"""The compiled search of the overview's router (`_route.c`), when it was built: `lib` is None otherwise and overview.py searches in Python."""
from __future__ import annotations

import ctypes as C
import os
from array import array
from typing import Any


def _load() -> Any:
    if os.environ.get("SCHEMAGEN_PURE"): return None      # the Python search, for the comparison
    try:
        from . import _route  # type: ignore[attr-defined]
        lib = C.CDLL(_route.__file__)
        f = lib.sg_route
    except (ImportError, OSError, AttributeError): return None
    p = C.c_void_p
    f.restype = C.c_int32
    f.argtypes = [C.c_int32, p, p, p, p, C.c_int32, C.c_int32, C.c_int32, p, C.c_int32, C.c_int32, C.c_int32, C.c_int64, p, p, p, C.c_int32, p, p]
    return lib


lib = _load()


def _at(a: Any) -> int:
    """The address of an array's or bytearray's memory (it is not resized while the grid lives)."""
    return C.addressof((C.c_char * (len(a) * getattr(a, "itemsize", 1))).from_buffer(a))


def search(grid: Any, first: int, goal: int, me: int, res: Any, res2: Any, box: tuple[int, int, int, int], cap: int, xc: int) -> list[int] | None:
    """Grid._search, compiled."""
    from .overview import ADJ, BEND
    if grid.scratch is None:
        z = bytes(16 * grid.W * grid.H)
        grid.scratch = [array("i", z), array("i", z), array("i", z), array("i", z)]      # cost, turn it was set in, state it was reached from, the path
        grid.turn = 0
    grid.turn += 1
    g, stamp, came, out = grid.scratch
    spent, window = C.c_int32(0), array("i", box)      # both named: they must outlive the call
    n = lib.sg_route(grid.W, _at(grid.blk), _at(grid.occ), _at(res), _at(res2), me, first, goal, _at(window), BEND, xc, ADJ, cap,
                     _at(g), _at(stamp), _at(came), grid.turn, _at(out), C.byref(spent))
    if n < 0: raise MemoryError("the router ran out of memory")
    grid.spent += spent.value
    return out[:n].tolist() if n else None
