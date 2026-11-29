"""Idea geom_1: deep tail buy rungs for extreme low clearings.

Keeps the 8 innermost buy rungs of the live book, then replaces the two outermost buy rungs with
deep limits (center - d1, center - d2). MW per rung is unchanged, so the side total stays at the cap.
Alt B also mirrors the two outermost sell rungs outside delivery hours 10..15.
Only G columns are used for decisions (here only the live center, which is built from G.fair and G.s_blend).
"""
import quick
from quick import G, grade, live_book, center
import numpy as np

# The on-disk quick_cache.pkl gate frame is stale (8184 rows vs 9079 hours), so rebuild G in memory only.
# Nothing is written to disk, and the baseline is recomputed from the live rule.
quick.G = quick._gate_frame()
quick._BASE.clear()
G = quick.G


def tail_book(buy_depths, sell_depths=None, sell_outside_midday=False):
    """Return the live book with buy rungs 8 and 9 moved to center - buy_depths, MW unchanged.

    buy_depths: (depth for rung 8, depth for rung 9) in EUR/MWh below the per-hour center.
    sell_depths: optional (height for rung 8, height for rung 9) above the center for sell rungs 8 and 9,
        applied only in hours outside 10..15 UTC when sell_outside_midday is True.
    """
    def book(scale):
        bid, bv, ask, sv = (np.array(a, float) for a in live_book(scale))
        c = center(scale)
        bid[:, 8] = c - buy_depths[0]
        bid[:, 9] = c - buy_depths[1]
        if sell_depths is not None and sell_outside_midday:
            hours = G.hour.to_numpy()  # UTC hour of each book row
            outside = ~((hours >= 10) & (hours <= 15))
            ask[outside, 8] = c[outside] + sell_depths[0]
            ask[outside, 9] = c[outside] + sell_depths[1]
        return bid, bv, ask, sv
    return book


if __name__ == "__main__":
    grade("geom1: base deep buy (40,70)", tail_book((40.0, 70.0)))
    grade("geom1: alt A buy (30,50)", tail_book((30.0, 50.0)))
    grade("geom1: alt B buy (50,100)+sell mirror", tail_book((50.0, 100.0), (40.0, 70.0), sell_outside_midday=True))
