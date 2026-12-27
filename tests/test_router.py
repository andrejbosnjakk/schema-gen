"""The overview's compiled search (D138) and the Python one it stands in for find the same path, cell for cell, so both draw the same page."""
import random

import pytest

from schemagen.drawing import _native
from schemagen.drawing.overview import Grid


def test_the_compiled_search_is_built():
    """Without it a 500-wire overview takes minutes: an install that lost its C compiler should be noticed here, not by a user."""
    assert _native.lib is not None


@pytest.mark.skipif(_native.lib is None, reason="no compiled search")
def test_compiled_and_python_search_find_the_same_path():
    found = 0
    for seed in range(60):
        rnd = random.Random(seed)
        g = Grid(0, 0, 5 * rnd.randint(8, 60), 5 * rnd.randint(8, 60))
        free = [c for c in range(g.W * g.H) if not g.blk[c]]
        for c in rnd.sample(free, len(free) // 6): g.blk[c] = 1
        for c in rnd.sample(free, len(free) // 5): g.occ[c] = rnd.choice((1, 2, 3, 4))
        for c in rnd.sample(free, len(free) // 9): g.res[c] = rnd.randint(1, 3)
        for c in rnd.sample(free, len(free) // 9): g.res2[c] = rnd.randint(1, 3)
        open_ = [c for c in free if not g.blk[c]]
        for _ in range(6):
            a, b = rnd.sample(open_, 2)
            args = (a * 4 + rnd.randrange(4), b * 4 + rnd.randrange(4), rnd.randint(1, 3), g.res, g.res2, (0, g.W - 1, 0, g.H - 1), rnd.choice((200, 10**7)), rnd.choice((4, 40)))  # noqa: E501
            s0 = g.spent; one = _native.search(g, *args)
            s1 = g.spent; two = g._search(*args)
            assert one == two and s1 - s0 == g.spent - s1, seed
            found += one is not None
    assert found > 60
