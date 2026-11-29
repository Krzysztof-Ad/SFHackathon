"""Idea geom_2: small marketable block on the forecast side.

When |s_blend| is large, make the innermost buy rung (or sell rung) marketable so it fills for certain
on the forecast side. Sell rungs are never made marketable in hours 10..15 UTC.
Variants: base (threshold 8, column 0), alt A (threshold 12, column 0), alt B (threshold 8, columns 0 and 1).
"""
import numpy as np

from quick import G, center, grade, live_book

S = G.s_blend.to_numpy()
HOUR = G.hour.to_numpy()
MIDDAY = (HOUR >= 10) & (HOUR <= 15)


def make_geom(threshold, n_rungs):
    """Return a book function: marketable limits on the first n_rungs rungs when |s| exceeds threshold."""

    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        c = center(scale)
        pos = S > threshold
        neg = (S < -threshold) & ~MIDDAY
        for j in range(n_rungs):
            bid[pos, j] = c[pos] + 60.0
            ask[neg, j] = c[neg] - 60.0
        return bid, bv, ask, sv

    return book


grade("geom2: base thr 8 col0", make_geom(8.0, 1))
grade("geom2: alt A thr 12 col0", make_geom(12.0, 1))
grade("geom2: alt B thr 8 col0-1", make_geom(8.0, 2))
