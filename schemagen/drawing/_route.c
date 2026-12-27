/* The inner loop of the overview's router (overview.py, Grid._search): A* over (cell, direction) states, the same search as the Python one, state for state,
   so both draw the same page (tests/test_router.py). Plain C on flat arrays the caller owns; loaded with ctypes, so it holds no lock while it runs. */
#define Py_LIMITED_API 0x030A0000
#include <Python.h>
#include <stdint.h>
#include <stdlib.h>

#if defined(_WIN32)
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

typedef struct { uint64_t *a; size_t n, cap; } Heap;

static int push(Heap *h, uint64_t k) {
    if (h->n == h->cap) {
        size_t c = h->cap ? 2 * h->cap : 4096;
        uint64_t *a = realloc(h->a, c * sizeof *a);
        if (!a) return 0;
        h->a = a; h->cap = c;
    }
    size_t i = h->n++;
    while (i) {
        size_t p = (i - 1) / 4;
        if (h->a[p] <= k) break;
        h->a[i] = h->a[p]; i = p;
    }
    h->a[i] = k;
    return 1;
}

static uint64_t pop(Heap *h) {
    uint64_t top = h->a[0], k = h->a[--h->n];
    size_t i = 0, n = h->n;
    for (;;) {
        size_t c = 4 * i + 1, m, e;
        if (c >= n) break;
        e = c + 4 < n ? c + 4 : n;
        m = c;
        for (size_t j = c + 1; j < e; j++) if (h->a[j] < h->a[m]) m = j;
        if (h->a[m] >= k) break;
        h->a[i] = h->a[m]; i = m;
    }
    if (n) h->a[i] = k;
    return top;
}

#define G ((1 << 24) - 1)

/* g, stamp, came: W*H*4 ints of scratch, valid where stamp == turn. box: lo_x, hi_x, lo_y, hi_y. Returns the length of the path written to out (goal first,
   states), 0 when there is none, -1 out of memory; *spent gets the states looked at. */
API int32_t sg_route(int32_t W, const uint8_t *blk, const uint8_t *occ, const int32_t *res, const int32_t *res2, int32_t me, int32_t start, int32_t goal,
                     const int32_t *box, int32_t bend, int32_t xc, int32_t adj, int64_t cap, int32_t *g, int32_t *stamp, int32_t *came, int32_t turn,
                     int32_t *out, int32_t *spent) {
    const int32_t delta[4] = {1, -1, W, -W};
    const int32_t gx = (goal >> 2) % W, gy = (goal >> 2) / W;
    Heap h = {0, 0, 0};
    int32_t len = 0, n = 0, c = start >> 2;
#define HX(x) ((x) > gx ? (x) - gx : gx - (x))
#define HY(y) ((y) > gy ? (y) - gy : gy - (y))
#define RELAX(s2, g2, f) do { int32_t s_ = (s2), g_ = (g2); if (stamp[s_] != turn || g_ < g[s_]) { stamp[s_] = turn; g[s_] = g_; came[s_] = st; \
        if (!push(&h, (uint64_t)(f) << 48 | (uint64_t)(G - g_) << 24 | (uint64_t)s_)) { free(h.a); return -1; } } } while (0)
    stamp[start] = turn; g[start] = 0; came[start] = -1;
    if (!push(&h, (uint64_t)(HX(c % W) + HY(c / W)) << 48 | (uint64_t)G << 24 | (uint64_t)start)) return -1;
    while (h.n) {
        uint64_t key = pop(&h);
        int32_t st = (int32_t)(key & 0xFFFFFF), gs = G - (int32_t)(key >> 24 & 0xFFFFFF);
        if (gs > g[st]) continue;
        if (st == goal) {
            for (int32_t q = st; q >= 0; q = came[q]) out[len++] = q;
            break;
        }
        if (++n > cap) break;
        c = st >> 2;
        int32_t d = st & 3, c2 = c + delta[d], x = c % W, y = c / W, x2 = x + (d == 0) - (d == 1), y2 = y + (d == 2) - (d == 3);
        if (!blk[c2] && (!res[c2] || res[c2] == me) && (d > 1 || !res2[c2] || res2[c2] == me) && box[0] <= x2 && x2 <= box[1] && box[2] <= y2 && y2 <= box[3]) {
            uint8_t b = occ[c2];
            int ok; int32_t cost;
            if (d < 2) { ok = !(b & 5); cost = 1 + (b & 2 ? xc : 0) + (adj && (occ[c2 + W] | occ[c2 - W]) & 1 ? adj : 0); }
            else { ok = !(b & 6); cost = 1 + (b & 1 ? xc : 0) + (adj && (occ[c2 + 1] | occ[c2 - 1]) & 2 ? adj : 0); }
            if (ok) RELAX(c2 * 4 + d, gs + cost, gs + cost + HX(x2) + HY(y2));
        }
        if (!occ[c] && (!res[c] || res[c] == me) && (!res2[c] || res2[c] == me)) {
            int32_t f = gs + bend + HX(x) + HY(y), o = d < 2 ? 2 : 0;
            RELAX(c * 4 + o, gs + bend, f);
            RELAX(c * 4 + o + 1, gs + bend, f);
        }
    }
    free(h.a);
    *spent = n;
    return len;
}

static struct PyModuleDef def = {PyModuleDef_HEAD_INIT, "_route", "The overview router's inner loop; called through ctypes.", -1, NULL, NULL, NULL, NULL, NULL};
PyMODINIT_FUNC PyInit__route(void) { return PyModule_Create(&def); }
