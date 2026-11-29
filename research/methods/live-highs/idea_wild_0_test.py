"""Catastrophe tier: park the outer rungs 40-80 EUR out so only extreme mispricings fill them.

Buy side: rungs 8 and 9 move to center - (D, D+15). Sell side on non-midday hours: rungs 8 and 9 move
to center + (D, D+15). Midday hours (10..15 UTC): the 35.0 rung (index 4) moves to center + D + 15.
MW per rung is unchanged. Variants: D = 50 (base), 40, 70.
"""
from quick import G, live_book, center, grade
import numpy as np

m = ((G.hour >= 10) & (G.hour <= 15)).to_numpy()
nm = ~m


def make_wild(D):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid, bv, ask, sv = (np.array(a, float) for a in (bid, bv, ask, sv))
        c = center(scale)
        bid[:, 8:10] = c[:, None] - np.array([D, D + 15.0])[None, :]
        ask[nm, 8:10] = c[nm, None] + np.array([D, D + 15.0])[None, :]
        ask[m, 4] = c[m] + D + 15.0
        return bid, bv, ask, sv
    return book


for D in (50.0, 40.0, 70.0):
    grade(f"wild0: catastrophe tier D={int(D)}", make_wild(D))
